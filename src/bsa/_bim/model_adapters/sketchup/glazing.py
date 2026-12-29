"""One net glass face per group. The SKP stores identity, never a second set of dimensions."""

from ...readback import Glazing
from ...readback.glazing import locate
from . import entities, mesh
from .coordinates import Pose, local_axis

TAG = "A-GLAZ"


def write(api, view, root, model):
    for space_uid, openings in locate(model).items():
        for uid, item in openings.items():
            corners = item["polygon_m"]
            base = corners[0]
            group = entities.group(api, root, uid, base)
            view.style(group, "glazing")
            mesh.fill(api, entities.items(api, group), local_axis(corners, base), faces=[((0, 1, 2, 3),)])
            entities.tag(api, group, dict(kind="glazing", uid=uid, space_uid=space_uid))
            yield uid, group


def read(api, group, spaces, *, uid, space_uid, pose=None, kind="Group"):
    body = entities.items(api, group, kind)
    faces = list(mesh.faces(api, body))
    if (
        len(faces) != 1
        or len(faces[0]) != 1
        or next(mesh.edges(api, body), None) is not None
        or api.scalar("EntitiesGetNumGroups", body)
        or api.scalar("EntitiesGetNumInstances", body)
    ):
        raise ValueError("Each SketchUp glazing group must contain one face without holes or other geometry")
    if pose is None:
        pose = Pose().child(api, group, kind)
    world = [pose.point(p) for p in faces[0][0]]
    return Glazing.measured(uid, world, spaces, space_uid=space_uid)
