"""Locate net glass polygons on actual wall segments in the source frame."""

from dataclasses import asdict
from math import dist, hypot

from .footprints import polygon
from .prism_faces import surfaces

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
    walls = _walls(shape, floor, height)
    used = {}
    polygons = {}
    for w in windows:
        if w["uid"] in polygons or min(w["width_m"], w["height_m"]) <= 2 * EPSILON:
            raise ValueError("Expected distinct, measurable net glazing rectangles")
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


def _walls(shape, floor, height):
    return {k: pts for k, (role, pts) in enumerate(surfaces(shape, floor, floor + height)) if role == "wall"}


def canonical_footprint(space):
    """Give measured panes stable wall IDs across rotated or reversed room rings."""
    return polygon(space)[0].normalize()


def _room(space):
    if space.height_m is None:
        raise ValueError("Glazing needs a measured room height: " + space.uid)
    return canonical_footprint(space), space.loops_m[0][0][2], space.height_m


def locate(model):
    """Check window-to-room references, wall footprint and mutual clearance."""
    by_room = {}
    for pane in model.glazing:
        by_room.setdefault(pane.space_uid, []).append(asdict(pane))
    result = {}
    for room in model.spaces:
        if room.uid in by_room:
            result[room.uid] = place(*_room(room), by_room.pop(room.uid))
    if by_room:
        raise ValueError("Unknown room for net glazing: " + next(iter(by_room)))
    return result


def _same_loop(actual, expected, tolerance):
    """Reversing face orientation or changing the first vertex is harmless."""
    return any(
        all(dist(actual[k], expected[(i + k * step) % 4]) <= tolerance for k in range(4))
        for i in range(4)
        for step in (1, -1)
    )


def measure(vertices, spaces, *, space_uid=None, tolerance=EPSILON):
    """Recover dimensions from geometry. Require one unambiguous supporting room wall."""
    if len(vertices) != 4:
        raise ValueError("Expected four corners on a net glazing face")
    a, b, c, d = sorted(vertices, key=lambda p: p[2])
    width = dist(a[:2], b[:2])
    height = (c[2] + d[2] - a[2] - b[2]) / 2
    if min(width, height) <= 2 * tolerance:
        raise ValueError("Degenerate glazing rectangle")
    window = dict(
        width_m=width,
        height_m=height,
        sill_center_m=tuple((x + y) / 2 for x, y in zip(a, b, strict=True)),
    )
    found = []
    for space in spaces:
        if space_uid is not None and space.uid != space_uid:
            continue
        if space.height_m is None:
            continue
        for wall in _walls(*_room(space)).values():
            result = _locate(wall, window)
            if result and _same_loop(vertices, result[1], tolerance):
                found.append(space.uid)
    if len(found) != 1:
        raise ValueError("Net glazing must be a vertical rectangle strictly within one unambiguous room wall")
    return dict(space_uid=found[0], **window)
