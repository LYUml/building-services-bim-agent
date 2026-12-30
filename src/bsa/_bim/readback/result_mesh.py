"""Measured workplanes for hosts whose polygons cannot reliably carry holes."""

from math import fsum

from .model import point
from .prism_faces import patches
from .result_grid import TOLERANCE


def facets(row):
    """Convert a sensor support into horizontal, simple patches in project metres."""
    from shapely import Polygon, force_2d

    rings = row["loops_m"]
    shape = force_2d(Polygon(rings[0], rings[1:]))
    z = row["point_m"][2]
    return [[[x, y, z] for x, y in outline] for outline in patches(shape)]


def measured(faces, *, tolerance=TOLERANCE):
    """Check actual host faces before reconstructing the outer and inner loops."""
    from shapely import Polygon, orient_polygons, union_all

    pieces = []
    height = None
    for face in faces:
        if len(face) < 3:
            raise ValueError("Missing vertices in a workplane face")
        vertices = [point(v) for v in face]
        if height is None:
            height = vertices[0][2]
        if any(abs(z - height) > tolerance for x, y, z in vertices):
            raise ValueError("Expected coplanar horizontal workplane faces")
        shape = Polygon([(x, y) for x, y, z in vertices])
        if not shape.is_valid or not shape.exterior.is_ccw or shape.area <= 0:
            raise ValueError("Invalid or reversed workplane face")
        pieces.append(shape)
    if not pieces:
        raise ValueError("Missing result surface")
    result = pieces[0] if len(pieces) == 1 else union_all(pieces)
    if (
        result.geom_type != "Polygon"
        or not result.is_valid
        or abs(fsum(p.area for p in pieces) - result.area) > max(1e-10, result.area * 1e-9)
    ):
        raise ValueError("Overlapping or disconnected faces within a result cell")
    shape = orient_polygons(result)
    return [
        [[x, y, height] for x, y in list(ring.coords)[:-1]] for ring in (shape.exterior, *shape.interiors)
    ]
