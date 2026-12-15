"""Reconcile duplicate exterior links and explicitly glazed doors for heat balance only."""

from collections import defaultdict
import math

import shapely as sh
from shapely.ops import nearest_points

from bsa.field import spaces
from .ifc_faces import GRID


def incidence(data):
    """Identify candidate conflicts using the actual opening and every room on the floor."""
    owners = defaultdict(list)
    for guid, room in data["rooms"].items():
        for tag in room.get("exterior_windows", []) + room.get("exterior_doors", []):
            owners[tag].append(guid)
    targets = {tag for tag, links in owners.items() if len(links) > 1}
    targets.update(
        tag for room in data["rooms"].values() for tag in room.get("exterior_doors", [])
    )
    if not targets:
        return {}
    elements = {e["guid"]: e for e in data["elements"]}
    result = {}
    for guid in sorted(targets):
        row = result[guid] = dict(declared=sorted(owners[guid]), status="review")
        opening = elements.get(guid)
        if opening:
            row["kind"] = opening["kind"]
        if (
            not opening
            or opening.get("section") != "void"
            or opening.get("kind") not in ("WINDOW", "DOOR")
        ):
            row["reason"] = "Check the filled opening and host"
            continue
        p = sh.from_wkt(opening["wkt"])
        if p.geom_type != "Polygon" or p.is_empty or not p.is_valid or p.interiors:
            row["reason"] = "Check the opening outline"
            continue
        width, depth, dx, dy = spaces.frame(p)
        if not width > depth + GRID or abs(p.area - width * depth) > 2 * GRID * (
            width + depth
        ):
            row["reason"] = "No unique rectangular opening axis"
            continue
        contacts = {}
        for tag, room in data["rooms"].items():
            if room["floor"] != opening["floor"] or tag not in elements:
                continue
            bottom = max(opening["z"], room["z"])
            top = min(opening["z"] + opening["h"], room["z"] + room["height_m"])
            if top - bottom <= GRID:
                continue
            shape = sh.from_wkt(elements[tag]["wkt"])
            if p.distance(shape) > GRID:
                continue
            length = sh.intersection(shape.boundary, p, grid_size=GRID).length
            if length > GRID:
                contacts[tag] = dict(length_m=length, height_m=top - bottom)
        row.update(
            kind=opening["kind"],
            contacts=contacts,
            width_m=width,
            opening_m2=width * opening["h"],
        )
        if len(contacts) != 1 or not contacts.keys() <= set(owners[guid]):
            row["reason"] = "Require one declared space at the opening"
            continue
        tag = next(iter(contacts))
        pt = p.centroid
        inside = nearest_points(sh.from_wkt(elements[tag]["wkt"]), pt)[0]
        a, b = pt.x - inside.x, pt.y - inside.y
        offset = a * dy - b * dx
        if (
            abs(abs(offset) - depth / 2) > 2 * GRID
            or abs(a * dx + b * dy) > 2 * GRID
            or contacts[tag]["height_m"] < opening["h"] - 2 * GRID
            or contacts[tag]["length_m"] > width + 2 * GRID
        ):
            row["reason"] = "Check opening centre and room height"
            continue
        sign = 1 if offset > 0 else -1
        row.update(
            status="single_contact",
            owner=tag,
            east=sign * dy,
            north=-sign * dx,
            center=[pt.x, pt.y],
            id=opening["id"],
        )
    return result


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


def apply(model, room, windows):
    """Keep window receivers unchanged. Project door glass only onto a verified outside face."""
    owner = model.get("ifc_rooms", {}).get(room["id"], {}).get("guid")
    result = list(windows)
    for info in model.get("thermal_openings", {}).values():
        if info["kind"] == "WINDOW":
            result = [w for w in result if w["id"] != info["id"]]
        if info["owner"] == owner:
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


def check_face(window, edge, area):
    x, y = edge["a"]
    u, v = edge["b"]
    dot = ((v - y) * window["east"] - (u - x) * window["north"]) / edge["length"]
    centre = sh.Point(window["center"])
    wall = sh.LineString([edge["a"], edge["b"]])
    if dot < 1 - 1.0e-6 or wall.distance(centre) > 0.55 or area + 1.0e-7 < window["m2"]:
        raise ValueError("Check the exterior face for " + window["id"])
