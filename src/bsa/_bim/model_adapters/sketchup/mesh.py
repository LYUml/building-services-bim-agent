"""SketchUp's shared-vertex geometry builder and independent edge and face reads."""

import ctypes as c
from ctypes import byref

from .native import Count, Point


def _loop(api, ids):
    ring = api.ref("LoopInputCreate")
    try:
        for i in ids:
            api.call("LoopInputAddVertexIndex", ring, Count(i))
        return ring
    except Exception:
        api.call("LoopInputRelease", byref(ring))
        raise


def fill(api, entities, vertices, *, edges=(), faces=()):
    """Faces are lists of loops of vertex indices. The first loop is exterior."""
    with api.owned("GeometryInput") as geom:
        points = (Point * len(vertices))(*(Point.metres(p) for p in vertices))
        api.call("GeometryInputSetVertices", geom, Count(len(points)), points)
        for a, b in edges:
            api.call("GeometryInputAddEdge", geom, Count(a), Count(b), byref(Count()))
        for outer, *holes in faces:
            ring = _loop(api, outer)
            added = Count()
            api.call("GeometryInputAddFace", geom, byref(ring), byref(added))
            for hole in holes:
                inner = _loop(api, hole)
                api.call("GeometryInputFaceAddInnerLoop", geom, added, byref(inner))
        api.call("EntitiesFill", entities, geom, c.c_bool(True))


def vertex(api, ref):
    point = Point()
    api.call("VertexGetPosition", ref, byref(point))
    return point.xyz()


def ring(api, loop):
    return tuple(vertex(api, v) for v in api.collect(loop, "Loop", "Vertices"))


def faces(api, entities):
    for face in api.collect(entities, "Entities", "Faces"):
        outer = api.ref("FaceGetOuterLoop", face)
        yield (ring(api, outer), *(ring(api, loop) for loop in api.collect(face, "Face", "InnerLoops")))


def edges(api, entities):
    for edge in api.collect(entities, "Entities", "Edges", c.c_bool(True)):
        yield (
            vertex(api, api.ref("EdgeGetStartVertex", edge)),
            vertex(api, api.ref("EdgeGetEndVertex", edge)),
        )


def path(api, entities, points, *, closed=False):
    count = len(points)
    if count < 2:
        raise ValueError("SketchUp path requires at least two points")
    pairs = [(i, (i + 1) % count) for i in range(count if closed else count - 1)]
    fill(api, entities, points, edges=pairs)


def only_edges(api, obj):
    body = api.ref("GroupGetEntities", obj)
    if any(api.scalar("EntitiesGetNum" + kind, body) for kind in ("Instances", "Groups", "Faces")):
        raise ValueError("Expected only SketchUp edges")
    return tuple(edges(api, body))
