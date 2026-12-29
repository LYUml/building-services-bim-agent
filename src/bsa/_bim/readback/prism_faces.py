"""Shared planar room patches without assumptions about adjacent thermal zones."""


def surfaces(shape, floor, top):
    """Yield outward-facing loops. A polygon patch cannot carry a hole."""
    from shapely import constrained_delaunay_triangles, orient_polygons

    shape = orient_polygons(shape)
    caps = constrained_delaunay_triangles(shape).geoms if shape.interiors else [shape]
    for patch in caps:
        points = list(orient_polygons(patch).exterior.coords)[:-1]
        yield "floor", [(*p, floor) for p in reversed(points)]
        yield "ceiling", [(*p, top) for p in points]
    for ring in (shape.exterior, *shape.interiors):
        boundary = list(ring.coords)
        for a, b in zip(boundary, boundary[1:]):
            if a == b:
                raise ValueError("Invalid zero length room boundary")
            yield "wall", [(*a, floor), (*b, floor), (*b, top), (*a, top)]
