"""Keep routed project air services tied to surveyed room and wall sections."""

import math
import re

import shapely as sh
from shapely import affinity

from bsa.field import spaces
from bsa.split_system import ifc_voids, ifc_footprint
from . import bank_space, ceiling_reserve, routed_openings
from .interference import SectionConflict
from .routed_air import fields, identity
from .wenta import number


def bodies(plan):
    for tag, n in plan["nodes"].items():
        x, y, z = n["xyz"]
        w, d, h = n["size"]
        rect = sh.box(x - w / 2, y - d / 2, x + w / 2, y + d / 2)
        yield (
            tag,
            affinity.rotate(rect, n["angle"], use_radians=True),
            z - h / 2,
            z + h / 2,
        )
    for tag, r in plan["ducts"].items():
        u, v = r["start"], r["end"]
        radius = r["mm"] / 2000
        low, high = sorted((u[2], v[2]))
        if math.dist(u[:2], v[:2]) < 1e-7:
            yield tag, sh.Point(u[:2]).buffer(radius, quad_segs=32), low, high
        elif high - low < 1e-7:
            yield (
                tag,
                sh.LineString([u[:2], v[:2]]).buffer(radius, cap_style="flat"),
                low - radius,
                high + radius,
            )
        else:
            raise ValueError("Use separate vertical and level runs at " + tag)


def parts(plan, gap, *, extra=(), pipes=None):
    rows = [*bodies(plan), *extra]
    lines = {**plan["ducts"], **(pipes or {})}
    index = sh.STRtree([p for _, p, _, _ in rows])
    for i, (tag, p, low, top) in enumerate(rows):
        for j in index.query(p, predicate="dwithin", distance=gap):
            if j <= i:
                continue
            other, q, z, end = rows[j]
            if any(
                a in lines and b in (lines[a]["a"], lines[a]["b"])
                for a, b in ((tag, other), (other, tag))
            ):
                continue
            if min(top, end) - max(low, z) > -gap + 1e-7 and p.distance(q) < gap - 1e-7:
                raise SectionConflict(
                    "Air service clash " + tag + " with " + other, tag, other
                )
    return rows


def pipe_space(plan, equipment, pipes, scene, policy):
    """Reserve access around the new equipment and insulated straight runs."""
    extra = []
    for tag, p, z, top in bodies(dict(nodes=equipment, ducts={})):
        zone = p.buffer(equipment[tag]["access_m"], join_style="mitre")
        extra.append((tag, zone, z, top))
    for tag, r in pipes.items():
        radius = max(0.024, (r["od_mm"] + 2 * r["insulation_mm"]) / 2000)
        start, end = r["start"], r["end"]
        low, high = sorted((start[2], end[2]))
        strip = sh.LineString([start[:2], end[:2]]).buffer(radius, cap_style="flat")
        extra.append((tag, strip, low - radius, high + radius))
    parts(plan, policy["clearance_m"], extra=extra, pipes=pipes)
    obstacles(plan, scene, extra, policy)
    for tag, p, low, top in extra:
        for room in scene:
            if (
                room["category"] == "area"
                and min(top, room["z"] + room["h"]) > max(low, room["z"])
                and room["p"].intersects(p)
            ):
                raise ValueError(
                    "Check proposed external service " + tag + " against " + room["id"]
                )


def cut(tag, r, wall, policy):
    """Accept a complete normal crossing with jambs, never a grazing duct."""
    a, b = r["start"], r["end"]
    axis = 0 if abs(b[0] - a[0]) > abs(b[1] - a[1]) else 1
    span = math.dist(a[:2], b[:2])
    if abs(a[2] - b[2]) > 1e-7 or span < 1e-6:
        raise SectionConflict("Inspect oblique or vertical wall clash " + tag, tag)
    # A normal crossing need not line up with the survey axes. Use the
    # duct's own frame for the same full-depth jamb and end checks.
    if abs(a[1 - axis] - b[1 - axis]) > 1e-7:
        u, v = ((j - i) / span for i, j in zip(a[:2], b[:2]))
        angle = math.atan2(v, u)
        local = affinity.rotate(wall["p"], -angle, origin=a[:2], use_radians=True)
        level_run = dict(r, end=[a[0] + span, a[1], a[2]])
        result = cut(tag, level_run, dict(wall, p=local), policy)
        d = result["centre_m"][0] - a[0]
        del result["axis"]
        result.update(centre_m=[a[0] + d * u, a[1] + d * v, a[2]], along=[-v, u])
        return result
    x, y, z = a
    half = r["mm"] / 2000 + policy["opening_margin_m"]
    limits = wall["p"].bounds
    left, right = limits[axis], limits[axis + 2]
    start, end = sorted((a[axis], b[axis]))
    centre = list(a)
    centre[axis] = (left + right) / 2
    jamb = half + 0.01
    box = (
        sh.box(left, y - jamb, right, y + jamb)
        if axis == 0
        else sh.box(x - jamb, left, x + jamb, right)
    )
    if not (
        start + 0.02 < left < right < end - 0.02
        and wall["p"].buffer(1e-5).covers(box)
        and wall["z"] + 0.01 <= z - half + 1e-6
        and z + half + max(0.01, policy["opening_head_m"])
        <= wall["z"] + wall["h"] + 1e-6
    ):
        raise SectionConflict("Check opening extent " + tag + " / " + wall["id"], tag)
    return dict(
        wall=wall["id"],
        guid=wall["guid"],
        duct=tag,
        axis=axis,
        centre_m=centre,
        opening_m=half * 2,
        depth_m=right - left,
        approval="required",
    )


def obstacles(plan, scene, rows, policy):
    physical = [s for s in scene if s["category"] != "area"]
    tree = sh.STRtree([s["p"] for s in physical])
    gap = policy["clearance_m"]
    reserve = max(gap, policy["opening_margin_m"])
    proposed = []
    for tag, p, low, top in rows:
        for j in sorted(tree.query(p, predicate="dwithin", distance=reserve)):
            s = physical[j]
            # A retained pipe includes its insulation or connection envelope.
            # Use the service gap. Wall penetration allowances apply to openings.
            allowance = gap if s["kind"] in ("WALL", "RETAINED_SERVICE") else reserve
            if (
                min(top, s["z"] + s["h"]) - max(low, s["z"]) <= -allowance + 1e-7
                or s["p"].distance(p) >= allowance - 1e-7
            ):
                continue
            if tag not in plan["ducts"] or s["kind"] != "WALL":
                raise SectionConflict("Obstruction " + tag + " / " + s["id"], tag)
            c = cut(tag, plan["ducts"][tag], s, policy)
            c["probe"] = tag + "@" + s["id"]
            proposed.append(c)
    return proposed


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
