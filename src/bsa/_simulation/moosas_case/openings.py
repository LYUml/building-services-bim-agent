"""Locate net glass polygons on actual wall segments in the source frame."""

from math import hypot

from ..readback.prism_faces import surfaces

EPSILON = 1e-6


def _locate(wall, window):
    x, y, z = window["sill_center_m"]
    a, b, c, _ = wall
    length = hypot(b[0] - a[0], b[1] - a[1])
    dx, dy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    along = (x - a[0]) * dx + (y - a[1]) * dy
    offset = (x - a[0]) * dy - (y - a[1]) * dx
    half = window["width_m"] / 2
    left, right = along - half, along + half
    top = z + window["height_m"]
    if abs(offset) > EPSILON or min(left, length - right, z - a[2], c[2] - top) <= EPSILON:
        return None
    corners = [
        [a[0] + dx * d, a[1] + dy * d, h] for d, h in ((left, z), (right, z), (right, top), (left, top))
    ]
    return (left, right, z, top), corners


def place(shape, floor, height, windows):
    walls = {k: pts for k, (role, pts) in enumerate(surfaces(shape, floor, floor + height)) if role == "wall"}
    used = {}
    polygons = {}
    for w in windows:
        candidates = [(k, match) for k, pts in walls.items() if (match := _locate(pts, w))]
        if len(candidates) != 1:
            raise ValueError("Window must fit inside exactly one wall: " + w["uid"])
        index, (bounds, corners) = candidates[0]
        left, right, bottom, top = bounds
        for l, r, b, t in used.setdefault(index, []):
            if min(right, r) >= max(left, l) - EPSILON and min(top, t) >= max(bottom, b) - EPSILON:
                raise ValueError("Adjacent glazing rectangles overlap or touch")
        used[index].append(bounds)
        polygons[w["uid"]] = dict(face=index, polygon_m=corners, area_m2=w["width_m"] * w["height_m"])
    return polygons
