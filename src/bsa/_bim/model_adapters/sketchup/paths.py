"""Place a marked object through its actual SketchUp group and component chain."""

import ctypes as c
from dataclasses import dataclass
from math import dist

from . import entities
from .coordinates import Pose
from .native import Ref


@dataclass(frozen=True)
class Node:
    kind: str
    ref: Ref

    def body(self, api):
        return entities.items(api, self.ref, self.kind)

    def pid(self, api):
        return entities.persistent(api, self.ref, self.kind)

    def name(self, api):
        return api.text(self.kind + "GetName", self.ref)


@dataclass(frozen=True)
class Occurrence:
    node: Node
    tag: str
    name: str
    ids: tuple[int, ...]
    pose: Pose
    evidence: dict


def _native(api, chain, ids, pose):
    """Bind a face leaf so that the last container is present in the native PID string."""
    faces = api.collect(chain[-1].body(api), "Entities", "Faces")
    if not faces:
        raise ValueError("Marked SketchUp objects need their own geometry")
    face = faces[0]
    fid = entities.persistent(api, face, "Face")
    if min(*ids, fid) <= 0:
        raise ValueError("Save the SketchUp model with persistent instance and face IDs")
    with api.owned("InstancePath") as path:
        for obj in chain:
            api.call("InstancePathPushInstance", path, entities.instance(api, obj.ref, obj.kind))
        api.call("InstancePathSetLeaf", path, api.cast("FaceToEntity", face))
        actual = api.text("InstancePathGetPersistentID", path)
        if (
            not api.scalar("InstancePathIsValid", path, kind=c.c_bool)
            or api.scalar("InstancePathGetFullDepth", path) != len(chain) + 1
            or actual != ".".join(map(str, (*ids, fid)))
        ):
            raise ValueError("SketchUp native occurrence path differs from model traversal")
        native = Pose().child(api, path, "InstancePath")
    if dist(native.origin, pose.origin) > 1e-7 or any(
        dist(x, y) > 1e-8 for x, y in zip(native.basis, pose.basis, strict=True)
    ):
        raise ValueError("SketchUp instance path and composed world transforms disagree")
    return dict(
        instance_path=".".join(map(str, ids)),
        face_path=actual,
        path_kinds=[part.kind for part in chain],
        path_names=[part.name(api) for part in chain],
        origin_m=pose.origin,
        axes=pose.basis,
    )


def locate(api, chain, tag):
    pose = Pose()
    for obj in chain:
        pose = pose.child(api, obj.ref, obj.kind)
    ids = tuple(obj.pid(api) for obj in chain)
    item = chain[-1]
    # Preserve the original evidence for jobs that used only simple top-level groups.
    nested = len(chain) > 1 or item.kind != "Group"
    evidence = _native(api, chain, ids, pose) if nested else {}
    return Occurrence(item, tag, item.name(api), ids, pose, evidence)
