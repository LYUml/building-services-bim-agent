"""Place each clipped polygon in its own named, editable group."""

import ctypes as c
from ctypes import byref

from ... import result_layout as layout
from .. import entities as ent
from .. import mesh, scene
from ..native import INCH, Count, Point, Ref
from . import ATTRIBUTES


def _note(api, body, text, position, font):
    ref = api.ref("TextCreate")
    try:
        api.call("TextSetString", ref, text.encode())
        api.call("TextSetFont", ref, font)
        api.call("TextSetPoint", ref, byref(Point.metres(position)), Ref())
        api.call("TextSetLeaderVector", ref, byref(Point(0, 0, 0)))
        api.call("TextSetColor", ref, byref((c.c_ubyte * 4)(*layout.INK, 255)))
        api.call("EntitiesAddTexts", body, Count(1), byref(ref))
    except Exception:
        api.call("TextRelease", byref(ref))
        raise


def _plan_view(api, document, view):
    camera = api.ref("ModelGetCamera", document)
    api.call(
        "CameraSetOrientation",
        camera,
        byref(Point.metres(view["position"])),
        byref(Point.metres(view["target"])),
        byref(Point(*view["up"])),
    )
    api.call("CameraSetPerspective", camera, c.c_bool(False))
    api.call("CameraSetOrthographicFrustumHeight", camera, c.c_double(view["height_m"] / INCH))


def _patch(api, body, name, row, paint):
    base = row["loops_m"][0][0]
    group = ent.group(api, body, name, base)
    members = ent.items(api, group)
    points = []
    loops = []
    for ring in row["loops_m"]:
        loops.append(list(range(len(points), len(points) + len(ring))))
        points.extend([v - b for v, b in zip(p, base, strict=True)] for p in ring)
    mesh.fill(api, members, points, faces=[loops])
    (surface,) = api.collect(members, "Entities", "Faces")
    api.call("FaceSetFrontMaterial", surface, paint)
    api.call("FaceSetBackMaterial", surface, paint)
    return group


def add(api, document, model, grid):
    field = grid["field"]
    plan = layout.plan(model, field)
    root = api.ref("ModelGetEntities", document)
    colours = {}

    def paint(row):
        rgb = tuple(row["rgb"])
        if rgb not in colours:
            colours[rgb] = scene._colour(api, document, "BSA " + bytes(rgb).hex().upper(), rgb)
        return colours[rgb]

    def container(layer, name):
        ref = ent.group(api, root, name)
        tag = scene._layer(api, document, layer, True)
        api.call("DrawingElementSetLayer", ent.drawing(api, ref), tag)
        return ref

    parent = container(layout.DATA, layout.group_name(field))
    ent.tag(api, parent, field, dictionary_name=ATTRIBUTES)
    body = ent.items(api, parent)
    for row in grid["cells"]:
        group = _patch(api, body, layout.cell_name(row, field), row, paint(row))
        ent.tag(
            api,
            group,
            {k: v for k, v in row.items() if k not in ("loops_m", "rgb")},
            dictionary_name=ATTRIBUTES,
        )
    for layer, items in ((layout.PANES, plan["panes"]), (layout.KEY, plan["key"])):
        body = ent.items(api, container(layer, layer))
        for name, row in items.items():
            _patch(api, body, name, row, paint(row))
    # New standalone models own their fonts. A text without a local font fails on save.
    fonts = api.collect(document, "Model", "Fonts")
    if not fonts:
        raise ValueError("The SketchUp model has no fonts for the legend")
    for text, position in plan["labels"]:
        _note(api, body, text, position, fonts[0])
    _plan_view(api, document, plan["camera"])
