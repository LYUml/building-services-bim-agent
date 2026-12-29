"""Native room shells with real inner loops. Only winding and ring order are attributes."""

from math import dist, isclose

from ...readback import Space
from ...readback.footprints import polygon
from . import entities, mesh

TOL = 1e-6


def _open(ring):
    return ring[:-1] if ring[0] == ring[-1] else ring


def _positive(ring):
    from shapely import LinearRing

    return bool(LinearRing(ring).is_ccw)


def _rotate(ring, i):
    return ring[i:] + ring[:i]


def _first(ring):
    return min(range(len(ring)), key=lambda i: tuple(round(n, 7) for n in ring[i]))


def _oriented(ring, ccw):
    return ring if _positive(ring) == ccw else ring[::-1]


def construct(space):
    """Index all floor, cap and wall loops around shared vertices."""
    _, order = polygon(space)
    points = []
    loops = []
    ring_info = []
    for k, i in enumerate(order):
        original = space.loops_m[i]
        ring = _open(original)
        ring_info.append(
            dict(index=i, ccw=_positive(ring), closed=len(original) > len(ring), start=_first(ring))
        )
        ring = _oriented(ring, k == 0)
        index = len(points)
        loops.append(tuple(range(index, index + len(ring))))
        points.extend(ring)
    faces = [tuple(r[::-1] for r in loops)]
    if space.height_m is not None:
        n = len(points)
        points = points + [(x, y, z + space.height_m) for x, y, z in points]
        faces.append(tuple(tuple(i + n for i in r) for r in loops))
        for loop in loops:
            for a, b in zip(loop, _rotate(loop, 1), strict=True):
                faces.append(((a, b, b + n, a + n),))
    return points, faces, ring_info


def _restore(rings, order):
    if not isinstance(order, list) or sorted(r["index"] for r in order) != list(range(len(rings))):
        raise ValueError("SketchUp floor loop count changed")
    restored = [None] * len(rings)
    for ring, data in zip(rings, order, strict=True):
        if (
            type(data["index"]) is not int
            or type(data["ccw"]) is not bool
            or type(data["closed"]) is not bool
            or type(data["start"]) is not int
            or not 0 <= data["start"] < len(ring)
        ):
            raise ValueError("Invalid SketchUp ring permutation")
        ring = _oriented(ring, data["ccw"])
        ring = _rotate(ring, (_first(ring) - data["start"]) % len(ring))
        restored[data["index"]] = ring + ring[:1] if data["closed"] else ring
    return tuple(restored)


def _equal(loop, other):
    if len(loop) != len(other):
        return False
    return any(
        all(dist(a, b) <= TOL for a, b in zip(loop, _rotate(other, i), strict=True))
        for i, p in enumerate(other)
        if dist(loop[0], p) <= TOL
    )


def check_faces(observed, points, faces):
    """Check full face membership and winding, independent of the order in the SKP."""
    remaining = list(observed)
    for face in faces:
        target = tuple(tuple(points[j] for j in loop) for loop in face)
        for i, actual in enumerate(remaining):
            if len(actual) == len(target) and all(_equal(a, b) for a, b in zip(actual, target, strict=True)):
                remaining.pop(i)
                break
        else:
            raise ValueError("SketchUp solid differs from its profile or measured axis")
    if remaining:
        raise ValueError("Unexpected faces in a SketchUp solid")


def read(api, group, pose, *, uid, number, name, order=None, area_m2=None, kind="Group"):
    body = entities.items(api, group, kind)
    faces = list(mesh.faces(api, body))
    if (
        not faces
        or list(mesh.edges(api, body))
        or api.scalar("EntitiesGetNumGroups", body)
        or api.scalar("EntitiesGetNumInstances", body)
    ):
        raise ValueError("Expected just the native faces of one SketchUp room")
    world = [tuple(tuple(pose.point(p) for p in ring) for ring in face) for face in faces]
    z = [p[2] for face in world for loop in face for p in loop]
    bottom, top = min(z), max(z)
    floors = [face for face in world if all(abs(p[2] - bottom) <= TOL for loop in face for p in loop)]
    if len(floors) != 1:
        raise ValueError("SketchUp room requires one flat floor")
    rings = floors[0]
    if order is not None:
        rings = _restore(rings, order)
    height = top - bottom if top - bottom > TOL else None
    room = Space(uid=uid, number=number, name=name, height_m=height, area_m2=area_m2, loops_m=rings)
    shape, _ = polygon(room, z_tolerance_m=TOL)
    volume = None
    if height is not None:
        points, expected, _ = construct(room)
        check_faces(world, points, expected)
        volume = entities.volume(api, group, kind)
        if not isclose(volume, shape.area * height, rel_tol=1e-6, abs_tol=1e-6):
            raise ValueError("SketchUp native volume differs from the measured space")
    elif len(faces) != 1:
        raise ValueError("Unexpected coplanar SketchUp room patches")
    return room, dict(
        area_m2=shape.area, holes=len(shape.interiors), native_volume_m3=volume, faces=len(faces)
    )
