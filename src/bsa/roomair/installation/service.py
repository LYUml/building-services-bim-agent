"""Coordinate both access hand options with the installed level geometry."""

from math import dist

from bsa.readback.section_plane import Plane

from .. import products
from .access import panels


def maintenance(circuits, elements, profiles, scene):
    """Alternative service hands on the fully occupied level. No assigned hand."""
    result = {}
    for zone, row in circuits.items():
        profile = products.for_indoor(row["indoor"])
        if profile is None:
            result[zone] = None
            continue
        unit = elements[row["supply"]["source"]]
        terminal = elements[row["supply"]["end"]]
        ret = elements[row["return_air"]["source"]]
        centre = tuple((x + y) / 2 for x, y in zip(terminal.origin_m, ret.origin_m, strict=True))
        if dist(centre, unit.origin_m) > 1e-6:
            raise ValueError("Off-centre equipment allocation " + unit.uid)
        plane = Plane.through(unit.origin_m, terminal.origin_m)
        result[zone] = panels(profile, plane, profiles[row["room"]], scene, unit)
    return result


def findings(access):
    """Treat an unsupported product or either blocked option as an open item."""
    zones = {}
    conflicts = []
    failures = []
    for zone, record in sorted(access.items()):
        if record is None:
            failures.append(zone + " no reviewed access profile")
            zones[zone] = {"assessed": False, "clear_hands": []}
            continue
        clear = []
        for hand, items in record["scenarios"].items():
            if all(row["clear_in_model"] for row in items.values()):
                clear.append(hand)
            for name, row in items.items():
                if row["clear_in_model"]:
                    continue
                conflicts.append(
                    dict(
                        zone=zone,
                        hand=hand,
                        panel=name,
                        inside_room=row["inside_room"],
                        overlaps=list(row["overlaps"]),
                    )
                )
                reason = "outside room" if not row["inside_room"] else "overlap " + ", ".join(row["overlaps"])
                failures.append(f"{zone} {hand} panel {name} {reason}")
        zones[zone] = {"assessed": True, "clear_hands": clear}
    if not zones:
        raise ValueError("No rooms for service access review")
    return dict(
        zones=zones,
        conflicts=conflicts,
        failures=failures,
        both_hands_clear=not failures,
        any_hand_each_room=all(v["clear_hands"] for v in zones.values()),
        hand_confirmed=False,
        ceiling_verified=False,
        design_accepted=False,
    )
