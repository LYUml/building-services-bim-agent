"""Visibility and isothermal jet coverage within measured floor polygons."""

from functools import lru_cache

import numpy as np
import shapely as sh


def throw_grid(p):
    a, bottom, x, y = p.bounds
    u, v = np.meshgrid(np.arange(a + 0.06, x, 0.12), np.arange(bottom + 0.06, y, 0.12))
    pts = np.column_stack([u.ravel(), v.ravel()])
    return pts[sh.contains_xy(p, *pts.T)]


class SightGrid:
    """Reuse a room's sight lines across fan speeds and exterior setbacks."""

    def __init__(self, p, *, points=None):
        self.room = p
        self.points = pts = throw_grid(p) if points is None else np.array(points, copy=True)
        pts.setflags(write=False)
        convex = p.equals(p.convex_hull)
        sight = p.buffer(0.00001)
        sh.prepare(sight)

        @lru_cache(maxsize=24)
        def visible(x, y):
            if points is None and convex and sh.contains_xy(p, x, y):
                mask = np.ones(len(pts), dtype=bool)
            else:
                origins = np.broadcast_to([x, y], pts.shape)
                mask = sh.covers(sight, sh.linestrings(np.stack([origins, pts], axis=1)))
            mask.setflags(write=False)
            return mask

        self.visible = visible


def coverage(p, points, src, radii, stable=False, *, sight=None):
    origin = np.broadcast_to(src, points.shape)
    near = np.sum((points - origin) ** 2, axis=1)
    if sight is None:
        visible = sh.covers(p.buffer(0.00001), sh.linestrings(np.stack([origin, points], axis=1)))
    else:
        if points is not sight.points or sight.room != p:
            raise ValueError("Mismatched visibility samples")
        visible = sight.visible(*src)
    if stable:
        # Round both independently to the same physical precision before the inclusive test.
        distance = np.rint(1e6 * np.sqrt(near))
        return [float((visible & (distance <= round(1e6 * r))).mean()) for r in radii]
    return [float((visible & (near <= r * r)).mean()) for r in radii]
