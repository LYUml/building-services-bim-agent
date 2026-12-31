"""Keep routed project air services tied to surveyed room and wall sections."""

import re

from bsa.field import spaces
from bsa.split_system import ifc_voids, ifc_footprint
from . import bank_space, ceiling_reserve, routed_openings
from .interference import SectionConflict
from .design_fields import fields, identity
from .wenta import number
from .route_geometry import bodies as bodies, obstacles, parts, pipe_space as pipe_space
from .wall_geometry import cut as cut


def context(plan, data, source, *, retained=None):
    policy = source["clearance"]
    fields(policy, "clearance_m free_m opening_margin_m opening_head_m")
    for name, v in policy.items():
        number(v, name, positive=True)
    if policy["opening_margin_m"] < policy["clearance_m"]:
        raise ValueError("Wall openings require at least the project clearance")
    selected = source["rooms"]
    if not selected or len({identity(k) for k in selected}) != len(selected):
        raise ValueError("Missing or duplicate rooms")
    floors = spaces.parse(data)
    plan["source_pending"] = list(data["pending"])
    if any("cell" in r for r in selected.values()):
        from bsa.split_system import ifc_cells

        profiles, evidence, remaining = ifc_cells.resolve(
            data, selected, clearance_m=policy["clearance_m"]
        )
        plan.update(
            room_cells=evidence,
            unselected_cells=remaining,
            room_guids={},
            unselected_rooms=[],
        )
        plan["source_pending"].extend(data["vertical_review"]["pending"])
        for floor in sorted({v["floor"] for v in profiles.values()}):
            plan["source_pending"].extend(data["enclosure_review"][floor]["pending"])
        plan["source_pending"].append(
            dict(
                reason="Coordination rooms derived from sections. Confirm uses, access, ceilings and missing partitions.",
                cells=sorted(v["cell"] for v in evidence.values()),
            )
        )
    else:
        for r in selected.values():
            fields(r, "guid use")
        wanted = [r["guid"] for r in selected.values()]
        if len(set(wanted)) != len(selected):
            raise ValueError("Duplicate selected IFC room")
        ifc_voids.check_rooms(data, wanted)
        if ifc_footprint.selected_holds(data, wanted):
            raise ValueError("Review selected IFC room outlines before authoring")
        by_guid = {
            e["guid"]: e
            for scene in floors.values()
            for e in scene
            if e["category"] == "area"
        }
        if set(wanted) - by_guid.keys():
            raise ValueError("Selected IFC room missing from the survey")
        if data.get("shading_assemblies"):
            from bsa.split_system.ifc_connections import conflicts

            if conflicts(data, wanted):
                raise ValueError("Check service clearance at shading devices")
        profiles = {k: by_guid[r["guid"]] for k, r in selected.items()}
        plan["room_guids"] = {k: v["guid"] for k, v in profiles.items()}
        plan["unselected_rooms"] = sorted(data["rooms"].keys() - set(wanted))
    rooms = {}
    levels = {}
    for key, record in selected.items():
        e = profiles[key]
        room = rooms[key] = dict(e, key=key, kind=record["use"])
        if (
            not isinstance(room["kind"], str)
            or not room["kind"].strip()
            or not room["kind"].isprintable()
            or room["p"].geom_type != "Polygon"
            or room["p"].interiors
        ):
            raise ValueError("Check room name or outline " + key)
        floor = room["floor"]
        lv = levels.setdefault(floor, dict(id=floor, z=e["z"], h=e["h"], rooms=[]))
        if abs(lv["z"] - e["z"]) > 1e-5:
            raise ValueError("Separate split levels " + floor)
        lv["h"] = max(lv["h"], e["h"])
        lv["rooms"].append(room)
    ordered = sorted(levels, key=lambda k: levels[k]["z"])
    if len({levels[k]["z"] for k in ordered}) != len(levels):
        raise ValueError("Ambiguous storey elevations")
    rows = parts(plan, policy["clearance_m"])
    # A misplaced opening can be on a different level from its declared wall.
    # Reserve the envelope without issuing a new opening or changing its host.
    held = list(ifc_voids.held_bodies(data))
    if any(r.get("reserved_voids") for r in plan.get("room_cells", {}).values()):
        held.extend(routed_openings.reserve(plan, data))
    if held:
        obstacles(plan, held, rows, policy)
    assigned = set()
    for tag, p, low, top in rows:
        n = plan["nodes"].get(tag)
        if n:
            floor = n["floor"]
            if floor not in levels:
                raise ValueError("Unknown device floor " + tag)
            n["floor"] = ordered.index(floor)
            if n["kind"] == "terminal":
                room = rooms[n["room"]]
                if (
                    floor != room["floor"]
                    or not room["p"].covers(p)
                    or low < room["z"]
                    or top > room["z"] + room["h"] + 1e-6
                ):
                    raise ValueError("Terminal outside its room " + tag)
                assigned.add(n["room"])
        for room in rooms.values():
            if (
                min(top, room["z"] + room["h"]) > max(low, room["z"])
                and room["p"].intersects(p)
                and (
                    low < room["z"] + policy["free_m"] - 1e-6
                    or top + policy["clearance_m"] > room["z"] + room["h"] + 1e-6
                )
            ):
                raise SectionConflict(
                    "Check service height " + tag + " / " + room["key"], tag
                )
    if assigned != rooms.keys():
        raise ValueError("Unserved rooms " + str(sorted(rooms.keys() - assigned)))
    ceiling_reserve.apply(plan, source, rooms, rows)
    service_cuts = []
    if "services" in source:
        from . import routed_piping, routed_sleeves, room_thermal, routed_exterior

        scene = [obj for values in floors.values() for obj in values]
        scene.extend(held)
        scene.extend(dict(r, category="area", id=key) for key, r in rooms.items())
        allowed = {}
        rejected = []
        exterior = (
            routed_exterior.prepare(plan, source, floors, data, rejected=rejected)
            if "exterior" in source
            else None
        )

        def check(equipment, pipes):
            if not allowed:
                allowed.update(routed_sleeves.permissions(source["services"], rooms))
                if allowed:
                    selected = {
                        r["key"]: r for path in allowed.values() for r, _ in path
                    }
                    if any(
                        "cell" not in source["rooms"][k]
                        or "soffit_edge" in r
                        or k in plan.get("ceiling_reserves", {})
                        for k, r in selected.items()
                    ):
                        raise ValueError(
                            "Use a verified wall cell and clear soffit for interior service pipes"
                        )
                    room_thermal.conditions(data, selected)
            if not allowed:
                pipe_space(plan, equipment, pipes, scene, policy)
            else:
                service_cuts[:] = routed_sleeves.review(
                    plan, equipment, pipes, scene, policy, allowed
                )
            if exterior:
                exterior(equipment, pipes)

        try:
            plan["pipe_checks"] = routed_piping.route(
                plan, source["services"], check, retained=retained
            )
        except routed_piping.NoRoute as exc:
            if rejected:
                raise routed_exterior.ExposureConflict(rejected) from exc
            raise
        if any("next_room" in c for c in service_cuts):
            plan["source_pending"].append(
                dict(
                    reason="Proposed transit through other rooms. Verify buildability, structural approval, fire stopping, acoustic treatment and access at each crossing."
                )
            )
        if exterior:
            plan["source_pending"].append(
                dict(
                    reason="Exterior point-source and station alignment sensitivity only. Confirm acoustic data, receiving locations, local wind, dispersion, operation and outdoor delivery on site."
                )
            )
    plan["levels"] = []
    for floor in ordered:
        cuts = obstacles(plan, floors[floor], rows, policy)
        if service_cuts:
            cuts.extend(c for c in service_cuts if rooms[c["room"]]["floor"] == floor)
            routed_sleeves.clearance(cuts)
        scene, probes = routed_openings.context(data, plan, floor)
        level = bank_space.context(scene, levels[floor], {"banks": [{"cuts": cuts}]})
        if probes:
            level["service_openings"] = probes
        plan["levels"].append(dict(level, air_openings=cuts))
    plan["storeys"] = ordered

    def printed(value, fallback, n):
        if (
            isinstance(value, str)
            and len(value) <= n
            and re.fullmatch(r"[A-Za-z0-9._ /+-]+", value)
            and value.strip()
        ):
            return value.strip()
        return fallback

    plan["storey_names"] = {
        k: printed(data.get("storey_evidence", {}).get(k, {}).get("name"), k, 40)
        for k in ordered
    }
    numbers = {
        k: printed(data["rooms"].get(v.get("guid"), {}).get("number"), k, 12)
        for k, v in rooms.items()
    }
    if len(set(v.casefold() for v in numbers.values())) != len(numbers):
        numbers = {k: k for k in rooms}
    plan["room_numbers"] = numbers
    ceiling_reserve.embed(plan)
    if any("soffit_edge" in r for r in plan.get("room_cells", {}).values()):
        from . import soffit_edge

        if "services" in plan:
            rows.extend(routed_sleeves.extents(**plan["services"]))
        soffit_edge.embed(plan, rows)
    for level in plan["levels"]:
        for r in level["boundaries"]:
            r["key"] = numbers[r["key"]]
    plan["room_areas_m2"] = {numbers[k]: v["p"].area for k, v in rooms.items()}
    return plan
