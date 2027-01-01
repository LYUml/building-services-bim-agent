"""Recover actual sleeve intervals from ducts and walls, without cutting the wall."""

from dataclasses import dataclass
from math import dist

from shapely import LineString, Point

from bsa.readback.air_envelopes import TOL


@dataclass(frozen=True)
class Crossing:
    wall: str
    door: str
    ends: tuple
    width: float
    clearance: float


def _span(line, wall):
    cut = line.intersection(wall.p)
    if cut.geom_type != "LineString" or cut.is_empty or cut.length <= 0:
        raise ValueError("Ambiguous penetration of " + wall.id)
    return tuple(sorted(line.project(Point(x)) for x in (cut.coords[0], cut.coords[-1])))


def permitted(site, axes, refs):
    def world(point):
        x, y, z = point
        return axes.x + x * axes.u - y * axes.v, axes.y + x * axes.v + y * axes.u

    nodes = {n["id"]: world(n["xyz_m"]) for n in site["nodes"]}
    margin = site["max_outer_diameter_m"] / 2 + site["clearance_m"]
    for edge in site["edges"]:
        if edge.get("interface") != "proposed-sleeve":
            continue
        (wall,) = edge["penetrations"]
        door = refs[edge["penetration_opening"]]
        line = LineString([nodes[edge[k]] for k in ("a", "b")])
        span = _span(line, refs[wall])
        ends = tuple(line.interpolate(d).coords[0] for d in span)
        above = site["z_m"] - margin - door.z - door.h
        if (
            refs[wall].kind != "WALL"
            or door.kind != "DOOR"
            or above <= 0
            or dist(span, edge["wall_span_m"]) > TOL
            or abs(above - edge["door_head_clearance_m"]) > TOL
            or edge["clear_width_m"] < 2 * margin
            or not door.p.buffer(TOL).covers(LineString(ends))
        ):
            raise ValueError("Crossing inconsistent with survey " + wall)
        yield Crossing(wall, door.id, ends, edge["clear_width_m"], above)


def review(occ, model):
    """Every observed wall cut needs exactly one measured proposal."""
    results = []
    walls = [w for w in occ.scope.references.values() if w.kind == "WALL" and w.meets(occ.z, occ.outer / 2)]
    for e in sorted(model.elements, key=lambda item: item.uid):
        extent = occ.shape(e)
        for wall in walls:
            if not extent.footprint.intersects(wall.p):
                continue
            if e.role != "duct":
                raise ValueError("Connection reserve touches wall " + wall.id)
            line = LineString([p[:2] for p in e.axis_m])
            start, end = _span(line, wall)
            points = tuple(line.interpolate(d).coords[0] for d in (start, end))
            options = [
                x
                for x in occ.scope.crossings
                if x.wall == wall.id and all(any(dist(p, q) <= TOL for q in x.ends) for p in points)
            ]
            if len(options) != 1:
                raise ValueError("Duct crossed wall outside the proposed sleeves: " + e.uid)
            link = options[0]
            results.append(
                dict(
                    duct=e.uid,
                    wall=link.wall,
                    opening_below=link.door,
                    entry_m=[*points[0], occ.z],
                    exit_m=[*points[1], occ.z],
                    thickness_on_axis_m=end - start,
                    projected_clear_width_m=link.width,
                    door_head_clearance_m=link.clearance,
                    reserved_width_m=occ.outer + 2 * occ.clearance,
                    approval="required",
                )
            )
    return results
