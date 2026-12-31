"""Translate approved glazing assignments to heat balance inputs, without an IFC reader."""

from collections import defaultdict
import math

import shapely as sh


# Existing room envelope limit on the unassigned area of each opening.
AREA_TOLERANCE_M2 = 0.0001


def allocation(data, scope, cfg):
    """Apply only a declared project convention. Never change architectural or acoustic roles."""
    policy = cfg.get("thermal_openings")
    if policy is None:
        return {}
    if (
        not isinstance(policy, dict)
        or set(policy) != {"basis", "source", "single_contact", "door_fractions"}
        or policy["basis"] not in ("assumption", "brief", "survey")
        or not isinstance(policy["source"], str)
        or not policy["source"].strip()
        or not policy["source"].isprintable()
        or len(policy["source"]) > 240
        or type(policy["single_contact"]) is not bool
        or not isinstance(policy["door_fractions"], dict)
    ):
        raise ValueError(
            "Identify thermal_openings basis, source, single_contact and door_fractions"
        )
    evidence = data.get("opening_contacts", {})
    selected = {}
    door_fractions = policy["door_fractions"]
    if set(door_fractions) - evidence.keys():
        raise ValueError("Unrecognised exterior door")
    for guid, info in evidence.items():
        assigned = guid in door_fractions
        if not assigned and (
            not policy["single_contact"]
            or len(info["declared"]) < 2
            or not set(info["declared"]).intersection(scope)
        ):
            continue
        if not assigned and info.get("kind") == "DOOR":
            continue
        if info["status"] != "single_contact":
            raise ValueError("Unresolved exterior opening " + guid)
        if assigned and (info["kind"] != "DOOR" or info["owner"] not in scope):
            raise ValueError("Use the exterior door of a selected space " + guid)
        if not assigned and info["kind"] != "WINDOW":
            continue
        fraction = door_fractions.get(guid, 1.0)
        if (
            type(fraction) not in (float, int)
            or not math.isfinite(fraction)
            or not 0 < fraction <= 1
        ):
            raise ValueError("Specify a positive glazed share up to one for " + guid)
        selected[guid] = dict(
            info,
            basis=policy["basis"],
            source=policy["source"],
            fraction=fraction,
            modelled_glass_m2=info["opening_m2"] * fraction,
        )
    return selected


def check_face(window, edge, area):
    x, y = edge["a"]
    u, v = edge["b"]
    dot = ((v - y) * window["east"] - (u - x) * window["north"]) / edge["length"]
    centre = sh.Point(window["center"])
    wall = sh.LineString([edge["a"], edge["b"]])
    if dot < 1 - 1.0e-6 or wall.distance(centre) > 0.55 or area + 1.0e-7 < window["m2"]:
        raise ValueError("Check the exterior face for " + window["id"])


class Assignments:
    """Index changes once per model. Leave acoustic receivers and source windows intact."""

    def __init__(self, records):
        self.excluded = set()
        self.by_room = defaultdict(list)
        seen = set()
        for info in records.values():
            if not info["id"] or info["id"] in seen:
                raise ValueError("Missing or repeated thermal opening identity")
            seen.add(info["id"])
            if info["kind"] == "WINDOW":
                self.excluded.add(info["id"])
            self.by_room[info["owner"]].append(info)

    def windows(self, owner, windows):
        result = [w for w in windows if w["id"] not in self.excluded]
        for info in self.by_room.get(owner, ()):
            result.append(
                dict(
                    id=info["id"],
                    m2=info["modelled_glass_m2"],
                    east=info["east"],
                    north=info["north"],
                    center=info["center"],
                    thermal_only=True,
                )
            )
        return result


def apply(model, room, windows):
    owner = model.get("ifc_rooms", {}).get(room["id"], {}).get("guid")
    return Assignments(model.get("thermal_openings", {})).windows(owner, windows)
