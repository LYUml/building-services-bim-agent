"""Closest points on two finite axes, adapted from DistSegmentSegment.h.

David Eberly, Geometric Tools, Redmond WA 98052
Copyright (c) 1998-2026
Distributed under the Boost Software License, Version 1.0.
See geometric_tools.LICENSE and geometric_tools.json for source and changes.
"""

from math import fsum


def _root(slope, left, right):
    if left >= 0:
        return 0.0
    if right <= 0:
        return 1.0
    r = -left / slope
    return r if r <= 1 else 0.5


def delta(p, q):
    return tuple(a - b for a, b in zip(p, q, strict=True))


def dot(p, q):
    return fsum(a * b for a, b in zip(p, q, strict=True))


def point(p, q, t):
    return tuple((1 - t) * a + t * b for a, b in zip(p, q, strict=True))


def parameters(p, q, r, s):
    """Return both axis fractions, including parallel and collapsed segments."""
    u, v, w = delta(q, p), delta(s, r), delta(p, r)
    a, b, c = dot(u, u), dot(u, v), dot(v, v)
    d, e = dot(u, w), dot(v, w)
    if not a:
        return 0.0, _root(c, -e, c - e) if c else 0.0
    lo = _root(a, d, d + a)
    if not c:
        return lo, 0.0
    hi = _root(a, d - b, d + a - b)

    def side(x):
        g = -e - b * x
        return x, _root(c, g, g + c)

    if lo == hi and lo in (0, 1):
        return side(lo)

    # Intersect a*x - b*y + d = 0 with the unit square. A boundary
    # solution at x=0 or x=1 still needs minimisation along that edge.
    def intersection(x, y):
        if x in (0, 1):
            y = (d + a * x) / b
            if not 0 <= y <= 1:
                y = 0.5
        return x, y

    x0, y0 = intersection(lo, 0.0)
    x1, y1 = intersection(hi, 1.0)
    h0 = (y1 - y0) * (c * y0 - b * x0 - e)
    if h0 >= 0:
        return side(x0) if x0 in (0, 1) else (x0, y0)
    h1 = (y1 - y0) * (c * y1 - b * x1 - e)
    if h1 <= 0:
        return side(x1) if x1 in (0, 1) else (x1, y1)
    t = h0 / (h0 - h1)
    return point((x0, y0), (x1, y1), t)
