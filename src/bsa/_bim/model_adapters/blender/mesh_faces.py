"""Read static Blender mesh coordinates. Geometry checks run in the BSA environment."""

from collections import Counter

from .inspection import validate_transform, world


def _faces(obj, scale, *, pane):
    if obj.type != "MESH":
        raise ValueError("Expected a Blender mesh for survey geometry: " + obj.name)
    mesh = obj.data
    points = [world(obj, scale, v.co) for v in mesh.vertices]
    rings = [list(p.vertices) for p in mesh.polygons]
    if not rings or {idx for r in rings for idx in r} != set(range(len(points))):
        raise ValueError("Empty or loose Blender survey vertices: " + obj.name)
    edges = Counter((a, b) for ring in rings for a, b in zip(ring, ring[1:] + ring[:1]))
    if len(mesh.edges) != len({tuple(sorted(edge)) for edge in edges}):
        raise ValueError("Extra or missing Blender survey edges: " + obj.name)
    if pane:
        if len(rings) != 1 or len(points) != 4 or len(edges) != 4:
            raise ValueError("Expected one Blender quadrilateral per net glass object")
    elif any(n != 1 or edges[b, a] != 1 for (a, b), n in edges.items()):
        raise ValueError("Each room needs one closed, consistently oriented Blender mesh")
    return [[points[i] for i in ring] for ring in rings]


def pane(obj, scale, *, uid, host):
    (vertices,) = _faces(obj, scale, pane=True)
    return dict(uid=uid, host=host, object=obj.name, vertices=vertices)


def survey(scene, scale, tags):
    import bpy

    rooms = []
    panes = []
    if any(k is not None for k in tags.values()):
        raise ValueError("Expected a tagged BSA exchange scene")
    for obj in scene.objects:
        groups = [g.name for g in obj.users_collection if g.name in ("A-ROOM", "A-GLAZ")]
        if not groups:
            continue
        if obj.parent or len(groups) != 1:
            raise ValueError("Blender survey meshes need a single role and no parent")
        validate_transform(obj)
        if groups[0] == "A-ROOM":
            rooms.append(dict(uid=obj.name, faces=_faces(obj, scale, pane=False)))
        else:
            panes.append(pane(obj, scale, uid=obj.name, host=None))
    if not rooms:
        raise ValueError("Expected a tagged BSA exchange or closed room meshes in the A-ROOM collection")
    return dict(
        survey=rooms,
        net_faces=panes,
        native={},
        evidence=dict(
            profile="A-ROOM",
            application=bpy.app.version_string,
            build=bpy.app.build_hash.decode(),
            scene=scene.name,
            length_scale_m=scale,
            ignored_untagged=len(tags) - len(rooms) - len(panes),
            swept_envelopes_checked=0,
        ),
    )
