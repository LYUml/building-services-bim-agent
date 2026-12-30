"""Shared planar room patches without assumptions about adjacent thermal zones."""


def patches(shape):
    """Yield counterclockwise planar patches without filling any holes."""
    from shapely import constrained_delaunay_triangles, orient_polygons

    caps = constrained_delaunay_triangles(shape).geoms if shape.interiors else [shape]
    for patch in caps:
        yield list(orient_polygons(patch).exterior.coords)[:-1]


def surfaces(shape, floor, top):
    """Yield outward-facing loops. A polygon patch cannot carry a hole."""
    from shapely import orient_polygons

    shape = orient_polygons(shape)
    for points in patches(shape):
        yield "floor", [(*p, floor) for p in reversed(points)]
        yield "ceiling", [(*p, top) for p in points]
    for ring in (shape.exterior, *shape.interiors):
        boundary = list(ring.coords)
        for a, b in zip(boundary, boundary[1:]):
            if a == b:
                raise ValueError("Invalid zero length room boundary")
            yield "wall", [(*a, floor), (*b, floor), (*b, top), (*a, top)]
