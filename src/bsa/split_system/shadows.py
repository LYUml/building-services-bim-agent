"""Conservative visibility bounds as a diffuser slides along a straight rail.

An interior sample behind a re-entrant wall can be inside the throw circle
and still be invisible. Subtract only certified proper crossings. Tangencies,
small edges and additional shadows may survive for the exact GEOS check.
"""

import numpy as np
import shapely as sh


def cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def blockers(room, points):
    """Keep edges with at least one sample strictly outside their half-plane."""
    if room.equals(room.convex_hull):
        return []
    outer = sh.orient_polygons(room.buffer(0.00001))
    if outer.geom_type != "Polygon":
        return []
    walls = []
    for ring in (outer.exterior, *outer.interiors):
        vertices = np.asarray(ring.coords)
        for a, b in zip(vertices[:-1], vertices[1:], strict=True):
            if np.linalg.norm(b - a) < 1e-4:
                continue
            ids = np.flatnonzero(cross(b - a, points - a) < -1e-9)
            if ids.size:
                walls.append((a, b, ids))
    return walls


def hidden(walls, points, origin, direction, start, end):
    """Return at most one conservative depth interval per sample.

    A ray from sample T to source S crosses oriented edge AB strictly
    when T is right of AB, S left of AB, A left of TS and B right of TS.
    With T fixed, the last three tests are affine in source depth. Intersect
    those half-lines with the rail. Keeping only the longest such interval
    per sample avoids double counting when several walls obstruct a ray.
    """
    if not walls:
        return None
    a0 = origin + start * direction
    a1 = origin + end * direction
    first = np.zeros(len(points))
    last = np.zeros(len(points))
    width = np.full(len(points), -1.0)
    for a, b, ids in walls:
        side0, side1 = cross(b - a, a0 - a), cross(b - a, a1 - a)
        if max(side0, side1) <= 1e-9:
            continue
        t = points[ids]
        left = np.zeros(len(t))
        right = np.ones(len(t))
        for v0, v1 in (
            (side0, side1),
            (cross(a0 - t, a - t), cross(a1 - t, a - t)),
            (cross(b - t, a0 - t), cross(b - t, a1 - t)),
        ):
            # Interpolate only across a sign change. At the clipped endpoint
            # the cross product remains strictly positive in square metres.
            delta = v1 - v0
            cut = np.divide(1e-9 - v0, delta, out=np.zeros_like(left), where=delta != 0)
            left = np.maximum(left, np.where(v0 > 1e-9, 0, np.where(v1 > 1e-9, cut, 2)))
            right = np.minimum(
                right, np.where(v1 > 1e-9, 1, np.where(v0 > 1e-9, cut, -1))
            )
        use = (right >= left) & (right - left > width[ids])
        keys = ids[use]
        first[keys] = start + left[use] * (end - start)
        last[keys] = start + right[use] * (end - start)
        width[keys] = (right - left)[use]
    ids = np.flatnonzero(width >= 0)
    return (ids, first[ids], last[ids]) if ids.size else None
