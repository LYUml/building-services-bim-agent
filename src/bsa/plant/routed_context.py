"""Keep routed project air services tied to surveyed room and wall sections."""

import math
import re

import shapely as sh
from shapely import affinity

from bsa.field import spaces
from bsa.split_system import ifc_voids, ifc_footprint
from . import bank_space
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


def parts(plan, gap):
    rows = list(bodies(plan))
    index = sh.STRtree([p for _, p, _, _ in rows])
    for i, (tag, p, low, top) in enumerate(rows):
        for j in index.query(p, predicate="dwithin", distance=gap):
            if j <= i:
                continue
            other, q, z, end = rows[j]
            if any(
                a in plan["ducts"]
                and b in (plan["ducts"][a]["a"], plan["ducts"][a]["b"])
                for a, b in ((tag, other), (other, tag))
            ):
                continue
            if min(top, end) - max(low, z) > -gap + 1e-7 and p.distance(q) < gap - 1e-7:
                raise ValueError("Air service clash " + tag + " with " + other)
    return rows


def cut(tag, r, wall, policy):
    """Accept a complete normal crossing with jambs, never a grazing duct."""
    a, b = r["start"], r["end"]
    axis = 0 if abs(b[0] - a[0]) > abs(b[1] - a[1]) else 1
    if abs(a[2] - b[2]) > 1e-7 or abs(a[1 - axis] - b[1 - axis]) > 1e-7:
        raise ValueError("Inspect oblique or vertical wall clash " + tag)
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
        and wall["z"] < z - half
        and z + half + policy["opening_head_m"] <= wall["z"] + wall["h"] + 1e-6
    ):
        raise ValueError("Check opening extent " + tag + " / " + wall["id"])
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
            allowance = gap if s["kind"] == "WALL" else reserve
            if (
                min(top, s["z"] + s["h"]) - max(low, s["z"]) <= -allowance + 1e-7
                or s["p"].distance(p) >= allowance - 1e-7
            ):
                continue
            if tag not in plan["ducts"] or s["kind"] != "WALL":
                raise ValueError("Obstruction " + tag + " / " + s["id"])
            c = cut(tag, plan["ducts"][tag], s, policy)
            c["probe"] = tag + "@" + s["id"]
            proposed.append(c)
    return proposed


def context(plan, data, source):
    policy = source["clearance"]
    fields(policy, "clearance_m free_m opening_margin_m opening_head_m")
    for name, v in policy.items():
        number(v, name, positive=True)
    if policy["opening_margin_m"] < policy["clearance_m"]:
        raise ValueError("Wall openings require at least the project clearance")
    selected = source["rooms"]
    if not selected or len({identity(k) for k in selected}) != len(selected):
        raise ValueError("Missing or duplicate rooms")
    if len({r["guid"] for r in selected.values()}) != len(selected):
        raise ValueError("Duplicate selected IFC room")
    wanted = [r["guid"] for r in selected.values()]
    ifc_voids.check_rooms(data, wanted)
    if ifc_footprint.selected_holds(data, wanted):
        raise ValueError("Review selected IFC room outlines before authoring")
    floors = spaces.parse(data)
    by_guid = {
        e["guid"]: e
        for scene in floors.values()
        for e in scene
        if e["category"] == "area"
    }
    rooms = {}
    levels = {}
    for key, record in selected.items():
        fields(record, "guid use")
        e = by_guid[record["guid"]]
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
                if floor != room["floor"] or not room["p"].covers(p):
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
                raise ValueError("Check service height " + tag + " / " + room["key"])
    if assigned != rooms.keys():
        raise ValueError("Unserved rooms " + str(sorted(rooms.keys() - assigned)))
    plan["levels"] = []
    for floor in ordered:
        cuts = obstacles(plan, floors[floor], rows, policy)
        level = bank_space.context(data, levels[floor], {"banks": [{"cuts": cuts}]})
        plan["levels"].append(dict(level, air_openings=cuts))
    plan["room_guids"] = {k: v["guid"] for k, v in rooms.items()}
    plan["source_pending"] = data["pending"]
    plan["unselected_rooms"] = sorted(data["rooms"].keys() - set(wanted))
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
        k: printed(data["rooms"][v["guid"]].get("number"), k, 12)
        for k, v in rooms.items()
    }
    if len(set(v.casefold() for v in numbers.values())) != len(numbers):
        numbers = {k: k for k in rooms}
    plan["room_numbers"] = numbers
    for level in plan["levels"]:
        for r in level["boundaries"]:
            r["key"] = numbers[r["key"]]
    plan["room_areas_m2"] = {numbers[k]: v["p"].area for k, v in rooms.items()}
    return plan
