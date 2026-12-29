"""Measure flat floors with vertical walls, including stepped ceilings and shafts."""

from collections import defaultdict
from dataclasses import dataclass

from .room_walls import EPS_M, EPS_M2, check_walls


@dataclass(frozen=True)
class RoomShell:
    footprint: object
    elevation: float
    ceilings: tuple[tuple[float, float], ...]

    @property
    def height(self):
        return self.ceilings[0][0] - self.elevation if len(self.ceilings) == 1 else None

    @property
    def volume(self):
        return sum((z - self.elevation) * area for z, area in self.ceilings)

    def loops(self):
        from shapely.geometry.polygon import orient

        shape = orient(self.footprint.normalize(), sign=1)
        return tuple(
            tuple((x, y, self.elevation) for x, y in list(boundary.coords)[:-1])
            for boundary in (shape.exterior, *shape.interiors)
        )


def _faces(loops, bottom):
    from shapely import Polygon

    floors, caps, sides = [], defaultdict(list), []
    for loop in loops:
        low = min(point[2] for point in loop)
        high = max(point[2] for point in loop)
        if high - low > EPS_M:
            sides.append(loop)
            continue
        patch = Polygon([p[:2] for p in loop])
        if not patch.is_valid or patch.area <= 0:
            raise ValueError("Invalid floor or ceiling patch")
        if low - bottom <= EPS_M:
            if patch.exterior.is_ccw:
                raise ValueError("Floor face must point down")
            floors.append(patch)
        else:
            if not patch.exterior.is_ccw:
                raise ValueError("Expected outward ceiling above one flat floor")
            caps[low].append(patch)
    if not floors or not caps or not sides:
        raise ValueError("Incomplete room shell")
    return floors, caps, sides


def _union(patches):
    from shapely import union_all

    shape = union_all(patches)
    if (
        shape.geom_type not in ("Polygon", "MultiPolygon")
        or not shape.is_valid
        or abs(shape.area - sum(p.area for p in patches)) > EPS_M2
    ):
        raise ValueError("Overlapping or invalid horizontal shell patches")
    return shape


def measure_shell(loops):
    if len(loops) < 5 or any(len(loop) < 3 for loop in loops):
        raise ValueError("Expected a closed vertical room shell")
    bottom = min(p[2] for loop in loops for p in loop)
    floors, caps, sides = _faces(loops, bottom)
    floor = _union(floors)
    ceiling = _union([part for group in caps.values() for part in group])
    if (
        floor.geom_type != "Polygon"
        or floor.symmetric_difference(ceiling).area > EPS_M2
        or floor.boundary.hausdorff_distance(ceiling.boundary) > EPS_M
    ):
        raise ValueError("Ceiling coverage differs from the floor")
    levels = sorted(caps)
    areas = tuple((z, sum(item.area for item in caps[z])) for z in levels)
    bands = []
    lower = bottom
    section = floor
    for index, z in enumerate(levels):
        if z - lower <= EPS_M:
            raise ValueError("Indeterminate ceiling elevation")
        bands.append((section, lower, z))
        if index + 1 < len(levels):
            section = section.difference(_union(caps[z]))
            if section.is_empty or section.geom_type not in ("Polygon", "MultiPolygon"):
                raise ValueError("Invalid ceiling step")
        lower = z
    check_walls(bands, sides)
    return RoomShell(floor, bottom, areas)
