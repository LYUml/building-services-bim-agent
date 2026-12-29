"""Recover ordered centrelines and check complete envelope topology against the recovered sections."""

from collections import defaultdict
from math import dist, isclose

from ...readback.primitives import body_spec
from ...readback.sections import delta, dot, unit
from ...readback.sweep_mesh import SIDES, envelope, polygon
from . import entities as ent
from . import mesh, rooms


def axis(api, group, pose):
    edges = mesh.only_edges(api, group)
    graph = defaultdict(set)
    for a, b in edges:
        graph[a].add(b)
        graph[b].add(a)
    ends = {v for v, other in graph.items() if len(other) == 1}
    if len(ends) != 2 or any(len(s) > 2 for s in graph.values()):
        raise ValueError("Expected an unbranched SketchUp centreline")
    first = min(ends, key=lambda p: dist(p, ent.ZERO))
    if dist(first, ent.ZERO) > rooms.TOL:
        raise ValueError("SketchUp centreline start is detached from its group origin")
    path = [first]
    while graph[path[-1]]:
        v = path[-1]
        w = graph[v].pop()
        graph[w].remove(v)
        path.append(w)
    if len(path) != len(edges) + 1:
        raise ValueError("Disconnected SketchUp centreline")
    return tuple(pose.point(p) for p in path)


def inspect(api, body, element):
    spec = body_spec(element)
    if spec is None and body is None:
        return None
    if not spec or body is None:
        raise ValueError("Missing or incompatible SketchUp straight run envelope")
    group, pose = body
    contents = ent.items(api, group)
    if any(api.scalar("EntitiesGetNum" + kind, contents) for kind in ("Instances", "Groups")) or next(
        mesh.edges(api, contents), None
    ):
        raise ValueError("Unexpected nested or loose geometry in a SketchUp run")
    faces = [tuple(tuple(pose.point(p) for p in ring) for ring in face) for face in mesh.faces(api, contents)]
    # The phase of a round mesh can change under rigid rotation. Infer it from
    # one cap vertex and still check every edge, face, radius and winding.
    phase = None
    if spec.shape == "round":
        caps = [f[0] for f in faces if len(f[0]) == SIDES]
        if len(caps) != 2:
            raise ValueError("Missing SketchUp circular run caps")
        start = min(caps, key=lambda ring: dist(ring[0], spec.start))
        phase = unit(delta(start[0], spec.start))
        if abs(dot(phase, spec.axis)) > 1e-6:
            raise ValueError("Skewed SketchUp run cap")
    points, expected = envelope(element, ent.ZERO, round_width=phase)
    rooms.check_faces(faces, points, [(face,) for face in expected])
    profile = polygon(spec.shape, spec.size)
    area = 0.5 * sum(
        a[0] * b[1] - a[1] * b[0] for a, b in zip(profile, profile[1:] + profile[:1], strict=True)
    )
    volume = ent.volume(api, group)
    if not isclose(volume, spec.length * area, rel_tol=1e-5, abs_tol=1e-8):
        raise ValueError("Unexpected native volume for SketchUp run")
    return dict(pid=ent.persistent(api, group), native_volume_m3=volume, faces=len(faces))
