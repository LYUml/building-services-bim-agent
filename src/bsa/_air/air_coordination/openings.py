"""Reconstruct every proposed penetration from the measured horizontal run and wall."""

from math import dist

from bsa.readback.air_envelopes import TOL
from bsa.readback.model import number, point
from shapely import LineString, Point


def _width(axis, wall, door):
    """Maximum centred strip within the projected opening, in the duct's own frame."""
    lo = 0.0
    hi = 2 * door.length
    # The two host profiles can share an edge up to IFC representation precision.
    limits = door.buffer(1e-9)
    for _ in range(36):
        width = (lo + hi) / 2
        strip = axis.buffer(width / 2, cap_style="flat")
        if limits.covers(wall.intersection(strip)):
            lo = width
        else:
            hi = width
    return lo


def _crossing(item, wall, door, margin, record):
    if item.role != "duct" or record["approval"] != "required" or door.kind != "door_opening":
        raise ValueError("Expected proposed duct passage above a measured door")
    line = LineString([p[:2] for p in item.axis_m])
    cut = line.intersection(wall.footprint)
    if cut.geom_type != "LineString" or cut.is_empty or cut.length <= TOL:
        raise ValueError("Wall is not crossed by the observed axis")
    start, end = sorted(line.project(Point(p)) for p in (cut.coords[0], cut.coords[-1]))
    z = item.axis_m[0][2]
    gap = z - margin - door.top
    span = _width(line, wall.footprint, door.footprint)
    if (
        gap <= 0
        or door.bottom >= door.top
        or z + margin > wall.top + TOL
        or z - margin < wall.bottom - TOL
        or start <= TOL
        or end >= line.length - TOL
        or span < 2 * margin - TOL
        or abs(span - number(record["projected_clear_width_m"])) > 2e-6
        or abs(gap - number(record["door_head_clearance_m"])) > TOL
        or abs(end - start - number(record["thickness_on_axis_m"])) > TOL
        or abs(2 * margin - number(record["reserved_width_m"])) > TOL
    ):
        raise ValueError("Door head or wall dimensions differ for " + item.uid)
    for key, station in (("entry_m", start), ("exit_m", end)):
        if dist(point(record[key]), (*line.interpolate(station).coords[0], z)) > TOL:
            raise ValueError("Penetration axis differs for " + item.uid)
    return dict(
        **record,
        measured_width_m=span,
        door_head_m=door.top,
        wall_part=wall.uid,
        door_part=door.uid,
        wall_top_m=wall.top,
    )


def verify(model, elements, scene, moving, records, outer, gap):
    refs = {e.uid: e.source_uid for e in model.architecture}
    doors = {}
    walls = []
    for p in scene.fabric:
        if p.kind == "door_opening":
            doors.setdefault(refs[p.uid], []).append(p)
        if p.kind == "wall":
            walls.append(p)
    expected = {(r["duct"], r["wall"]): r for r in records}
    if len(expected) != len(records):
        raise ValueError("Repeated proposed sleeve")
    results = []
    for uid, body in sorted(moving.items()):
        for wall in sorted(walls, key=lambda w: w.uid):
            if body.overlap(wall) <= TOL or not wall.footprint.intersects(body.footprint):
                continue
            record = expected.pop((uid, refs[wall.uid]), None)
            if record is None:
                raise ValueError("Missing proposed crossing for " + uid)
            candidates = doors.get(record["opening_below"], [])
            if len(candidates) != 1:
                raise ValueError("Missing or ambiguous measured door below " + uid)
            results.append(_crossing(elements[uid], wall, candidates[0], outer / 2 + gap, record))
    if expected:
        raise ValueError("Unexpected proposed penetration")
    return tuple(sorted(results, key=lambda r: (r["duct"], r["wall"])))
