"""Observe actual SketchUp faces, materials, hierarchy and camera in a new process."""

import ctypes as c
from ctypes import byref

from ... import result_layout as layout
from .. import entities as ent
from .. import mesh, scene
from ..coordinates import Pose
from ..native import INCH, Point, Ref
from . import ATTRIBUTES


def _visible(api, ref, kind="Group"):
    item = ent.drawing(api, ref, kind)
    tag = api.ref("DrawingElementGetLayer", item)
    if api.scalar("DrawingElementGetHidden", item, kind=c.c_bool) or not api.scalar(
        "LayerGetVisibility", tag, kind=c.c_bool
    ):
        raise ValueError("Hidden result or display layer in SketchUp")


def _colour(api, face, side):
    material = api.ref("FaceGet" + side + "Material", face)
    colour = (c.c_ubyte * 4)()
    api.call("MaterialGetColor", material, byref(colour))
    if api.scalar("MaterialGetUseOpacity", material, kind=c.c_bool) or colour[3] != 255:
        raise ValueError("Expected opaque result colour")
    return list(colour[:3])


def _face(api, ref, parent):
    _visible(api, ref)
    body = ent.items(api, ref)
    if any(
        api.scalar("EntitiesGetNum" + kind, body) for kind in ("Groups", "Instances", "Texts")
    ) or api.scalar("EntitiesGetNumEdges", body, c.c_bool(True)):
        raise ValueError("Unexpected content in a result cell")
    (face,) = api.collect(body, "Entities", "Faces")
    _visible(api, face, "Face")
    colour = _colour(api, face, "Front")
    if colour != _colour(api, face, "Back"):
        raise ValueError("Mismatched result colour on the back of a face")
    (rings,) = mesh.faces(api, body)
    pose = parent.child(api, ref)
    return dict(rgb=colour, loops_m=[[pose.point(p) for p in loop] for loop in rings])


def _labels(api, body, pose):
    for ref in api.collect(body, "Entities", "Texts"):
        _visible(api, ref, "Text")
        path = Ref()
        p = Point()
        api.call("TextGetPoint", ref, byref(p), byref(path))
        if path.ptr:
            api.call("InstancePathRelease", byref(path))
        if api.scalar("TextGetLeaderType", ref, kind=c.c_int) != 0:
            raise ValueError("Unexpected leader on the result key")
        yield api.text("TextGetString", ref), pose.point(p.xyz())


def _camera(api, document):
    camera = api.ref("ModelGetCamera", document)
    p, t, up = Point(), Point(), Point()
    api.call("CameraGetOrientation", camera, byref(p), byref(t), byref(up))
    if api.scalar("CameraGetPerspective", camera, kind=c.c_bool):
        raise ValueError("Expected orthographic result map")
    height = api.scalar("CameraGetOrthographicFrustumHeight", camera, kind=c.c_double) * INCH
    return dict(position=p.xyz(), target=t.xyz(), up=(up.x, up.y, up.z), height_m=height)


def _find(api, document):
    root = api.ref("ModelGetEntities", document)
    if any(
        api.scalar("EntitiesGetNum" + kind, root) for kind in ("Faces", "Instances", "Texts")
    ) or api.scalar("EntitiesGetNumEdges", root, c.c_bool(True)):
        raise ValueError("Unexpected loose objects in the map")
    layers = {}
    for g in api.collect(root, "Entities", "Groups"):
        tag = scene.tag_name(api, g)
        native = ent.record(api, g)
        if native is not None:
            if native.get("kind") == "space" and tag == "05 BSA Spaces":
                if api.scalar(
                    "LayerGetVisibility",
                    api.ref("DrawingElementGetLayer", ent.drawing(api, g)),
                    kind=c.c_bool,
                ):
                    raise ValueError("Room shell obscures the result map")
                continue
            if native.get("kind") == "glazing" and tag == "12 BSA Net glazing":
                _visible(api, g)
                continue
            raise ValueError("Unknown engineering object or changed layer in result map")
        if tag in layers or tag not in (layout.DATA, layout.KEY, layout.PANES):
            raise ValueError("Unexpected SketchUp result group")
        _visible(api, g)
        body = ent.items(api, g)
        if (
            api.scalar("EntitiesGetNumFaces", body)
            or api.scalar("EntitiesGetNumInstances", body)
            or api.scalar("EntitiesGetNumEdges", body, c.c_bool(True))
            or tag != layout.KEY
            and api.scalar("EntitiesGetNumTexts", body)
        ):
            raise ValueError("Unexpected objects on " + tag)
        layers[tag] = (g, body, Pose().child(api, g))
    if layers.keys() != {layout.DATA, layout.KEY, layout.PANES}:
        raise ValueError("Expected result, scale and glazing layers")
    return layers


def extract(api, document):
    layers = _find(api, document)
    group, body, pose = layers[layout.DATA]
    field = ent.record(api, group, dictionary_name=ATTRIBUTES)
    if not field or api.text("GroupGetName", group) != layout.group_name(field):
        raise ValueError("Missing or relabelled result field")
    cells = []
    identities = {}
    for g in api.collect(body, "Entities", "Groups"):
        values = ent.record(api, g, dictionary_name=ATTRIBUTES)
        if not values or api.text("GroupGetName", g) != layout.cell_name(values, field):
            raise ValueError("Missing or relabelled result on a sensor")
        cells.append(dict(**values, **_face(api, g, pose)))
        identities[values["sensor"]] = ent.persistent(api, g)
    plan = dict(camera=_camera(api, document))
    for tag, key in ((layout.PANES, "panes"), (layout.KEY, "key")):
        _, body, pose = layers[tag]
        items = {}
        for g in api.collect(body, "Entities", "Groups"):
            name = api.text("GroupGetName", g)
            if name in items:
                raise ValueError("Repeated drawing key")
            items[name] = _face(api, g, pose)
        plan[key] = items
        if tag == layout.KEY:
            plan["labels"] = list(_labels(api, body, pose))
    return dict(grid=dict(field=field, cells=cells), plan=plan, persistent_ids=identities)
