"""Circle and polygon intersection for radial diffuser footprints in plan.

Adapted from KACTL CirclePolygonIntersection.h, chilli and Takanori MAEHARA.
Licence CC0. See circular_area.json for revisions, links, hashes and changes.
"""

import math


def _wedge(p, q, r):
    """Integrate signed circular sectors outside the chord and triangles inside."""

    def cross(a, b):
        return a[0] * b[1] - a[1] * b[0]

    def sector(a, b):
        return 0.5 * r * r * math.atan2(cross(a, b), a[0] * b[0] + a[1] * b[1])

    x, y = p
    dx, dy = q[0] - x, q[1] - y
    span = dx * dx + dy * dy
    if not span:
        return 0.0
    # Squared perpendicular distance avoids subtracting large, nearly
    # equal projections when a short edge is far from the origin.
    radicand = r * r - cross(p, q) ** 2 / span
    if radicand <= 0:
        return sector(p, q)
    mid = -(dx * x + dy * y) / span
    half = math.sqrt(radicand / span)
    start, end = max(0.0, mid - half), min(1.0, mid + half)
    if end <= start:
        return sector(p, q)
    a = x + dx * start, y + dy * start
    b = x + dx * end, y + dy * end
    return sector(p, a) + cross(a, b) / 2 + sector(b, q)


def covered(cell, point, radius):
    """Area inside both a simple assignment polygon and its own throw circle."""
    if not (
        cell.geom_type == "Polygon"
        and cell.is_valid
        and not cell.interiors
        and not cell.is_empty
        and math.isfinite(radius)
        and radius > 0
        and len(point) == 2
        and all(math.isfinite(a) for a in point)
    ):
        raise ValueError(
            "Supply coverage needs a simple cell, centre and positive radius"
        )
    xy = [(x - point[0], y - point[1]) for x, y in cell.exterior.coords]
    total = abs(math.fsum(_wedge(a, b, radius) for a, b in zip(xy, xy[1:])))
    bound = min(cell.area, math.pi * radius * radius)
    if total > bound + 1e-8:
        raise ValueError("Check circle and polygon intersection")
    return min(total, bound)
