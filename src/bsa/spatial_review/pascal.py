"""From Pascal Group Inc., zone-coverage.ts (MIT). See pascal.LICENSE and upstream.json."""

from math import sqrt
import shapely as sh

OVERLAP_M2 = 0.10
UNCOVERED_M2 = 0.30
MIN_WIDTH = 0.15
NEAR = 0.30


def equivalent_width(area, perimeter):
    return (perimeter - sqrt(max(0.0, perimeter * perimeter - 16 * area))) / 4


def wide_enough(piece):
    r = MIN_WIDTH / 2
    core = piece.buffer(-r, join_style="mitre")
    if core.is_empty:
        return []
    return sh.get_parts(piece.intersection(core.buffer(r, join_style="mitre")))


def strips(region, minimum):
    for source in sh.get_parts(region):
        if source.area < minimum:
            continue
        for piece in wide_enough(source):
            area = piece.area
            width = equivalent_width(area, piece.length)
            if area >= minimum and width >= MIN_WIDTH - 1e-6:
                p = piece.representative_point()
                yield dict(
                    area_m2=area,
                    equivalent_width_m=width,
                    xy=[p.x, p.y],
                    geometry=piece,
                )


def coverage(areas, obstructions, boundary, stairs=()):
    """Zone claims on clear floor. Preserve unknown when enclosure cannot be read."""
    solid = sh.union_all(obstructions)
    if obstructions and solid.is_empty:
        raise ValueError("Unmeasurable wall union")
    ids = sorted(areas)
    zones = [areas[i].difference(solid) for i in ids]
    checks = []
    for i, j in sh.STRtree(zones).query(zones, predicate="intersects").T:
        if i >= j:
            continue
        for part in strips(zones[i].intersection(zones[j]), OVERLAP_M2):
            part.pop("geometry")
            checks.append(dict(rule="zones_overlap", ids=[ids[i], ids[j]], **part))
    if boundary is None or boundary.is_empty:
        return dict(coverage_status="unknown", checks=checks)
    claimed = sh.union_all([*zones, *stairs])
    if areas and claimed.is_empty:
        raise ValueError("Unmeasurable zone union")
    unclaimed = boundary.difference(solid).difference(claimed)
    for part in strips(unclaimed, UNCOVERED_M2):
        point = part.pop("geometry")
        near = sorted((p.distance(point), key) for key, p in areas.items())
        checks.append(
            dict(
                rule="floor_unclaimed",
                ids=[key for d, key in near if d <= NEAR],
                **part,
            )
        )
    return dict(coverage_status="measured", checks=checks)
