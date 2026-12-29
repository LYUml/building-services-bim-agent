"""Horizontal room polygons for neutral CAD profiles and geometry checks."""


def polygon(space, *, z_tolerance_m=1e-8):
    from shapely.geometry import Polygon

    if not space.loops_m:
        raise ValueError("Room boundary required: " + space.uid)
    z = space.loops_m[0][0][2]
    if any(abs(p[2] - z) > z_tolerance_m for ring in space.loops_m for p in ring):
        raise ValueError("Sloping room boundary: " + space.uid)
    loops = [[p[:2] for p in ring] for ring in space.loops_m]
    order = sorted(range(len(loops)), key=lambda i: Polygon(loops[i]).area, reverse=True)
    shape = Polygon(loops[order[0]], [loops[i] for i in order[1:]])
    if not shape.is_valid or shape.area <= 0:
        raise ValueError("Invalid room boundary: " + space.uid)
    return shape, order


def _same_level_or_overlap(a, b):
    za, zb = a.loops_m[0][0][2], b.loops_m[0][0][2]
    if abs(za - zb) <= 1e-8:
        return True
    if a.height_m is None or b.height_m is None:
        return False
    return min(za + a.height_m, zb + b.height_m) - max(za, zb) > 1e-8


def require_separate(spaces, footprints):
    """Reject overlapping floor outlines or intersecting measured vertical prisms."""
    from shapely import STRtree

    tree = STRtree(footprints)
    for i, shape in enumerate(footprints):
        for j in tree.query(shape, predicate="intersects"):
            if (
                j > i
                and _same_level_or_overlap(spaces[i], spaces[j])
                and shape.intersection(footprints[j]).area > 0
            ):
                raise ValueError(
                    "Overlapping or nested A-ROOM outlines require explicit room and void identities"
                )
