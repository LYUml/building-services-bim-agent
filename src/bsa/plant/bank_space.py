"""Clearances and proposed service openings against surveyed wall sections."""

from itertools import combinations
import shapely as sh

from bsa.field import spaces
from bsa.roomair import native


def coordinate_height(net, rooms, rows, air):
    """Lower each connected system together. Never reduce a specified opening."""
    top = min(r["z"] + r["h"] for r in rooms)
    bores = [(k, d["mm"]) for k, d in net["ducts"].items() if d["role"] == "main"]
    key, mm = max(bores, key=lambda pair: pair[1])
    z = net["ducts"][key]["start"][2]
    old = top - z - mm / 2000 - air["opening_margin_m"]
    shift = max(0.0, round(air["opening_head_m"] - old, 6))
    updated = {k: dict(row, free_m=row["free_m"] - shift) for k, row in rows.items()}
    if any(row["free_m"] < air["free_m"] - 1e-7 for row in updated.values()):
        raise ValueError("Opening head conflicts with finished ceiling at " + key)
    if shift:
        for d in net["ducts"].values():
            for loc in ("start", "end"):
                d[loc][2] = round(d[loc][2] - shift, 6)
        for n in net["nodes"].values():
            for loc in ("xyz", "label"):
                if loc in n:
                    n[loc][2] = round(n[loc][2] - shift, 6)
    return updated, dict(
        duct=key,
        initial_head_m=old,
        shift_m=shift,
        head_m=old + shift,
        centre_m=z - shift,
    )


def solids(net):
    for key, n in net["nodes"].items():
        x, y, z = n["xyz"]
        dx, dy, h = n["size"]
        bottom = z - h / 2
        if "diffuser" in n:
            panel = n["diffuser"]
            dx = dy = max(dx, panel["module_mm"] / 1000)
            bottom -= (panel["extension_mm"] + panel["projection_mm"]) / 1000
        yield (
            key,
            sh.box(x - dx / 2, y - dy / 2, x + dx / 2, y + dy / 2),
            bottom,
            z + h / 2,
        )
    for key, d in net["ducts"].items():
        line = sh.LineString([d["start"][:2], d["end"][:2]])
        radius = d["mm"] / 2000
        z = d["start"][2]
        yield key, line.buffer(radius, cap_style="flat"), z - radius, z + radius


def check_spacing(banks, air):
    parts = {}
    ducts = {}
    for entry in banks:
        net = entry["network"]
        for k, p, a, c in solids(net):
            if k in parts:
                raise ValueError("Duplicate air service mark " + k)
            parts[k] = (p, a, c)
        ducts.update(net["ducts"])
    for key, other in combinations(parts, 2):
        if any(
            a in ducts and b in (ducts[a]["a"], ducts[a]["b"])
            for a, b in ((key, other), (other, key))
        ):
            continue
        p, z, top = parts[key]
        q, low, high = parts[other]
        if (
            min(top, high) - max(z, low) > -air["clearance_m"] + 1e-7
            and p.distance(q) < air["clearance_m"] - 1e-7
        ):
            raise ValueError("Air service clash " + key + " with " + other)


def penetrations(net, rooms, scene, air):
    walls = [o for o in scene if o["kind"] == "WALL"]
    hazards = [o for o in scene if o["category"] != "area" and o["kind"] != "WALL"]
    excluded = [
        o
        for o in scene
        if o["category"] == "area" and o["id"] not in {r["id"] for r in rooms}
    ]
    commissioning = []
    for key, p, z, top in solids(net):
        n = net["nodes"].get(key)
        d = net["ducts"].get(key)
        outside = (n and n["kind"] in ("AHU", "hood")) or (d and d["role"] == "weather")
        if not outside and (
            z < rooms[0]["z"] + air["free_m"] - 1e-6
            or top + air["clearance_m"] > rooms[0]["z"] + rooms[0]["h"] + 1e-6
        ):
            raise ValueError("Vertical clearance " + key)
        if any(p.intersects(o["p"]) for o in excluded):
            raise ValueError("Route crosses unserved room " + key)
        if outside and any(
            o["category"] == "area" and o["p"].intersects(p) for o in scene
        ):
            raise ValueError("Unverified platform area " + key)
        for h in hazards:
            gap = max(air["clearance_m"], air["opening_margin_m"])
            if (
                min(h["z"] + h["h"], top) - max(z, h["z"]) > -gap
                and h["p"].distance(p) < gap
            ):
                raise ValueError("Opening or obstruction " + key + " / " + h["id"])
        for wall in walls:
            if wall["p"].distance(p) >= air["clearance_m"]:
                continue
            if not d or d["role"] != "main":
                raise ValueError("Unexpected wall clash " + key + " / " + wall["id"])
            x1, y1, x2, y2 = wall["p"].bounds
            diameter = d["mm"] / 1000
            y = d["start"][1]
            mid = d["start"][2]
            half = diameter / 2 + air["opening_margin_m"]
            a, c = sorted([d["start"][0], d["end"][0]])
            box = sh.box(x1, y - half, x2, y + half)
            if not (
                a + 0.02 < x1 < x2 < c - 0.02
                and wall["p"].buffer(0.0001).covers(box)
                and wall["z"] < mid - half
                and mid + half + air["opening_head_m"] <= wall["z"] + wall["h"] + 1e-6
            ):
                raise ValueError("Wall opening extent " + key + " / " + wall["id"])
            commissioning.append(
                dict(
                    wall=wall["id"],
                    guid=wall["guid"],
                    duct=key,
                    centre_m=[(x1 + x2) / 2, y, mid],
                    opening_m=2 * half,
                    depth_m=x2 - x1,
                    approval="required",
                )
            )
    if len(commissioning) != 2 * len(rooms):
        raise ValueError("Unresolved physical boundaries for " + net["tag"])
    check_spacing([{"network": net}], air)
    return commissioning


def openings(plan):
    return [c for v in plan["banks"] for c in v["cuts"]] + [
        row["cut"]
        for row in plan.get("separate_exhaust", {}).get("circuits", {}).values()
    ]


def additional_rooms(m, plan):
    if "separate_exhaust" not in plan:
        return []
    level = spaces.parse(m)[m["zones"][0]["floor"]]
    by_guid = {o["guid"]: o for o in level if o["category"] == "area"}
    result = []
    for c in plan["separate_exhaust"]["circuits"].values():
        entry = c["entry"]
        space = by_guid[entry["guid"]]
        p = space["p"]
        if p.geom_type != "Polygon" or len(p.interiors):
            raise ValueError(
                "Review independent ventilation room boundary " + space["id"]
            )
        result.append(
            dict(
                space,
                key=entry["zone"],
                net_area_m2=p.area,
                kind="Makeup" if entry["code"] == "S" else "Sanitary exhaust",
            )
        )
    return result


def cut_outline(cut, trim=0):
    """World footprint of the proposed square wall opening in metres."""
    x, y, _ = cut["centre_m"]
    half = cut["opening_m"] / 2 - trim
    t = cut["depth_m"] / 2
    if half <= 0 or t <= 0:
        raise ValueError("Opening is smaller than the context allowance")
    if "along" in cut:
        u, v = cut["along"]
        return sh.Polygon(
            [
                (x + a * v + b * u, y - a * u + b * v)
                for a, b in ((-t, -half), (t, -half), (t, half), (-t, half))
            ]
        )
    if cut.get("axis", 0) == 1:
        return sh.box(x - half, y - t, x + half, y + t)
    return sh.box(x - t, y - half, x + t, y + half)


def context(m, level, plan):
    scene = spaces.parse(m)[level["id"]].copy()
    for cut in openings(plan):
        z = cut["centre_m"][2]
        half = cut["opening_m"] / 2
        # context() expands its architectural opening cutter by 2 mm in plan.
        poly = cut_outline(cut, 0.002)
        scene.append(
            dict(category="opening", kind="SERVICE", z=z - half, h=2 * half, p=poly)
        )
    rooms = level["rooms"] + additional_rooms(m, plan)
    return native.context(dict(level, rooms=rooms), scene)
