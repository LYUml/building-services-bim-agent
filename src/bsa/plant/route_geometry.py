"""Air service envelopes, access allowances and clearance checks.

Geometry and elevations are in metres. Duct diameters and pipe sections are in mm.
Only explicit connections may overlap. Proposed wall cuts still require approval.
"""

import math

import shapely as sh
from shapely import affinity

from .interference import SectionConflict
from .wall_geometry import cut


def access(cabinet, unit, outline, rows, gap, *, side=None):
    """Clear the full local end panel on either side orthogonal to the runs."""
    x, y, z = cabinet["xyz"]
    width, depth, h = unit["size"]
    for sign in unit.get("access_sides", (1, -1)):
        if side is not None and side != sign:
            continue
        a = x + sign * width / 2
        bay = affinity.rotate(
            sh.box(a, y - depth / 2, a + sign * unit["access_m"], y + depth / 2),
            cabinet["angle"],
            origin=(x, y),
            use_radians=True,
        )
        if outline.covers(bay) and all(p.distance(bay) >= gap - 1e-7 for p in rows):
            return dict(side=sign, depth_m=unit["access_m"], wkt=bay.wkt)
    raise ValueError("No clear end panel at unit")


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
                a in lines and b in (lines[a]["a"], lines[a]["b"]) for a, b in ((tag, other), (other, tag))
            ):
                continue
            if min(top, end) - max(low, z) > -gap + 1e-7 and p.distance(q) < gap - 1e-7:
                raise SectionConflict("Air service clash " + tag + " with " + other, tag, other)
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
                raise ValueError("Check proposed external service " + tag + " against " + room["id"])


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


def hoods(source, omit=()):
    # Protect the other selected rooms, including during a linked load change.
    nodes = {k: n for k, n in source["nodes"].items() if n["kind"] == "hood" and k not in omit}
    return [
        dict(mark=k, kind="intake" if k.startswith("HI") else "extract", shape=p)
        for k, p, _, _ in bodies(dict(nodes=nodes, ducts={}))
    ]
