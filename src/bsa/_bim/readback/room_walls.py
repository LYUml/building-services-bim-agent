"""Check every vertical wall patch against the oriented perimeter at its own height."""

from dataclasses import dataclass
from math import dist

# A shell can split one wall into many arbitrary polygons around openings.
# Compare the union of those polygons in wall coordinates, keeping opposite
# facing patches distinct. Total side area alone cannot detect an offset hole.
EPS_M = 1e-6
EPS_M2 = 1e-6


@dataclass(frozen=True)
class Wall:
    origin: tuple
    tangent: tuple
    patch: object
    line: object


def _project(xy, origin, tangent):
    dx, dy = xy[0] - origin[0], xy[1] - origin[1]
    tx, ty = tangent
    return dx * tx + dy * ty, dx * ty - dy * tx


def _wall(points):
    from shapely import LineString, Polygon

    a = points[0][:2]
    b = max((p[:2] for p in points), key=lambda xy: dist(a, xy))
    length = dist(a, b)
    if length <= EPS_M:
        raise ValueError("Zero-width wall")
    tangent = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
    projected = []
    for point in points:
        x, offset = _project(point, a, tangent)
        if abs(offset) > EPS_M:
            raise ValueError("Expected vertical planar walls")
        projected.append((x, point[2]))
    polygon = Polygon(projected)
    if not polygon.is_valid or polygon.area <= 0:
        raise ValueError("Invalid vertical wall face")
    if not polygon.exterior.is_ccw:
        tangent = (-tangent[0], -tangent[1])
        projected = [(-x, y) for x, y in projected]
        polygon = Polygon(projected)
    low, _, high, _ = polygon.bounds

    def xy(x):
        return (a[0] + x * tangent[0], a[1] + x * tangent[1])

    return Wall(a, tangent, polygon, LineString([xy(low), xy(high)]))


def check_opening(wall, opening):
    """Require an outward face strictly within the actual supporting patch."""
    from shapely import Polygon

    host = _wall(wall)
    coords = []
    for point in opening:
        x, offset = _project(point, host.origin, host.tangent)
        if abs(offset) > EPS_M:
            raise ValueError("Opening does not lie in its host wall")
        coords.append((x, point[2]))
    patch = Polygon(coords)
    if (
        not patch.is_valid
        or not patch.exterior.is_ccw
        or not host.patch.contains(patch)
        or host.patch.boundary.distance(patch) <= EPS_M
    ):
        raise ValueError("Opening must face outward and fit its actual wall patch")


def _strips(bands):
    from shapely import LineString, box, orient_polygons

    for floor, bottom, top in bands:
        footprint = orient_polygons(floor)
        polygons = footprint.geoms if footprint.geom_type == "MultiPolygon" else (footprint,)
        for polygon in polygons:
            for ring in [polygon.exterior, *polygon.interiors]:
                points = list(ring.coords)
                for a, b in zip(points, points[1:]):
                    length = dist(a, b)
                    if not length:
                        continue
                    tangent = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
                    yield Wall(a, tangent, box(0, bottom, length, top), LineString([a, b]))


def _overlap(wall, strip):
    from shapely.affinity import translate

    if sum(u * v for u, v in zip(wall.tangent, strip.tangent, strict=True)) < 1 - 1e-10:
        return None
    start, offset = _project(wall.origin, strip.origin, strip.tangent)
    if abs(offset) > EPS_M or any(
        abs(_project(p, strip.origin, strip.tangent)[1]) > EPS_M for p in wall.line.coords
    ):
        return None
    return translate(wall.patch, xoff=start).intersection(strip.patch)


def check_walls(bands, sides):
    from shapely import STRtree, union_all

    strips = list(_strips(bands))
    tree = STRtree([s.line for s in strips])
    pieces = [[] for _ in strips]
    for points in sides:
        wall = _wall(points)
        area = 0.0
        for index in tree.query(wall.line, predicate="dwithin", distance=EPS_M):
            part = _overlap(wall, strips[index])
            if part is not None and part.area:
                pieces[index].append(part)
                area += part.area
        if abs(area - wall.patch.area) > EPS_M2:
            raise ValueError("Extra, reversed or misplaced wall face")
    for strip, group in zip(strips, pieces, strict=True):
        area = strip.patch.area
        if (
            not group
            or abs(sum(g.area for g in group) - area) > EPS_M2
            or area - union_all(group).area > EPS_M2
        ):
            raise ValueError("Missing or overlapping wall coverage")
