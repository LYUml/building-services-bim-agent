"""Recover identities and measured geometry from the saved Blender scene."""

from collections import defaultdict

from ...readback import (
    SCHEMA,
    ArchitecturalPart,
    Element,
    Model,
    Port,
    Space,
    envelopes,
    to_document,
)
from ...readback.model import number
from . import mesh_faces
from .inspection import (
    check_envelope,
    read_axis,
    read_profile,
    validate_transform,
    vector,
    world,
)


def _values(obj, *keys):
    return {k: obj.get("bsa_" + k) for k in keys}


def _observed(obj, attr):
    flag = obj["bsa_has_" + attr]
    if type(flag) is not bool:
        raise ValueError("Expected a Blender observation flag")
    return flag


def _port(obj, scale, tags):
    peer = obj.get("bsa_peer")
    if peer is not None and (tags.get(peer) != "port" or tags.get(peer.parent) != "element"):
        raise ValueError("Invalid Blender peer object reference")
    return Port(
        **_values(
            obj, "id", "direction", "service", "system", "shape", "flow_l_s", "assigned_l_s", "connected"
        ),
        size_m=tuple(obj.get("bsa_size_m", ())),
        origin_m=world(obj, scale) if _observed(obj, "origin_m") else None,
        normal=vector(obj, 2) if _observed(obj, "normal") else None,
        width_axis=vector(obj, 0) if _observed(obj, "width_axis") else None,
        peers=((peer.parent["bsa_uid"], peer["bsa_id"]),) if peer is not None else (),
    )


def _element(obj, children, scale, tags, info):
    if obj.type != "EMPTY" or len(children["axis"]) > 1 or len(children["envelope"]) > 1:
        raise ValueError("Each element needs one parent and at most one centreline and one envelope")
    axis = children["axis"][0] if children["axis"] else None
    body = children["envelope"][0] if children["envelope"] else None

    def rotate(axis):
        from mathutils import Vector

        from ...readback.sections import unit

        return unit(tuple(obj.matrix_world.to_3x3() @ Vector(axis)))

    properties = {k: obj["bsa_" + k] for k in envelopes.FIELDS if "bsa_" + k in obj}
    result = Element(
        box=envelopes.extract(properties, rotate=rotate),
        **_values(obj, "uid", "role", "mark", "fitting", "length_m", "flow_l_s"),
        origin_m=world(obj, scale) if _observed(obj, "origin_m") else None,
        axis_m=read_axis(axis, scale) if axis else (),
        ports=tuple(_port(p, scale, tags) for p in children["port"]),
    )
    info.update(
        axis=axis.name if axis else None,
        ports={p["bsa_id"]: p.name for p in children["port"]},
        envelope=body.name if check_envelope(body, result, scale) else None,
    )
    return result


def read_scene(scene):
    import bpy

    if scene.get("bsa_profile") not in (None, SCHEMA) or scene.unit_settings.system != "METRIC":
        raise ValueError("Expected a tagged BSA exchange scene with metric units")
    scale = number(scene.unit_settings.scale_length, positive=True)
    tags = {obj: obj.get("bsa_kind") for obj in scene.objects}
    if scene.get("bsa_profile") is None:
        return mesh_faces.survey(scene, scale, tags)
    windows = []
    children = defaultdict(lambda: defaultdict(list))
    for obj, kind in tags.items():
        if kind is None:
            if any(c.name == "A-GLAZ" for c in obj.users_collection):
                raise ValueError("Do not mix tagged Blender data with survey glazing")
            continue
        validate_transform(obj)
        if kind == "glazing":
            if tags.get(obj.parent) != "space":
                raise ValueError("Blender net glass needs a room parent")
            windows.append(mesh_faces.pane(obj, scale, uid=obj["bsa_uid"], host=obj.parent["bsa_uid"]))
        elif kind in ("axis", "envelope", "port"):
            if tags.get(obj.parent) != "element":
                raise ValueError("Orphan Blender engineering object: " + obj.name)
            if kind == "port" and obj.type != "EMPTY":
                raise ValueError("Expected an empty connector object")
            children[obj.parent][kind].append(obj)
        elif kind not in ("element", "space", "architecture") or obj.parent:
            raise ValueError("Unknown or nested Blender root object: " + obj.name)
    elements, rooms, parts = [], [], []
    native = {}
    for obj, kind in tags.items():
        if kind not in ("element", "space", "architecture"):
            continue
        info = dict(object=obj.name, kind=kind)
        native[obj["bsa_uid"]] = info
        if kind == "element":
            elements.append(_element(obj, children[obj], scale, tags, info))
        else:
            loops, height = read_profile(obj, scale)
            profile = Space(
                **_values(obj, "uid", "name", "number", "area_m2"), loops_m=loops, height_m=height
            )
            if kind == "architecture":
                parts.append(
                    ArchitecturalPart.from_profile(
                        profile, kind=obj["bsa_part_kind"], source_uid=obj["bsa_source_uid"]
                    )
                )
            else:
                rooms.append(profile)
    if scene.get("bsa_architecture_count", 0) != len(parts):
        raise ValueError("Missing or unexpected Blender architectural profiles")
    count = scene.get("bsa_glazing_count", 0)
    if type(count) is not int or count != len(windows):
        raise ValueError("Missing or unexpected Blender glazing")
    model = Model(
        frame=scene["bsa_frame"], elements=tuple(elements), spaces=tuple(rooms), architecture=tuple(parts)
    )
    return dict(
        model=to_document(model),
        **({"net_faces": windows} if windows else {}),
        native=native,
        evidence=dict(
            application=bpy.app.version_string,
            build=bpy.app.build_hash.decode(),
            scene=scene.name,
            length_scale_m=scale,
            ignored_untagged=sum(k is None for k in tags.values()),
            swept_envelopes_checked=sum(bool(row.get("envelope")) for row in native.values()),
        ),
    )
