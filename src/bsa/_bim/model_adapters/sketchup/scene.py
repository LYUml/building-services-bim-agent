"""Metric display, independently switchable tags, colours and an axonometric camera."""

import ctypes as c
from ctypes import byref
from math import dist

from ...readback.envelopes import corners
from .entities import drawing
from .native import INCH, Count, Point


def _units(api, model):
    manager = api.ref("ModelGetOptionsManager", model)
    provider = api.ref("OptionsManagerGetOptionsProviderByName", manager, b"UnitsOptions")
    with api.owned("TypedValue") as typed:
        for key, value in ((b"LengthFormat", 0), (b"LengthUnit", 2), (b"AreaUnit", 4), (b"VolumeUnit", 4)):
            api.call("TypedValueSetInt32", typed, c.c_int32(value))
            api.call("OptionsProviderSetValue", provider, key, typed)


def _layer(api, model, name, show):
    layer = api.ref("LayerCreate")
    api.call("LayerSetName", layer, name.encode())
    api.call("ModelAddLayers", model, Count(1), byref(layer))
    api.call("LayerSetVisibility", layer, c.c_bool(show))
    return layer


def _colour(api, model, name, rgb):
    material = api.ref("MaterialCreate")
    api.call("MaterialSetName", material, name.encode())
    api.call("MaterialSetColor", material, byref((c.c_ubyte * 4)(*rgb, 255)))
    api.call("ModelAddMaterials", model, Count(1), byref(material))
    return material


class View:
    def __init__(self, api, document, *, show_rooms, show_glazing=False):
        self.api = api
        _units(api, document)
        self.tags = {}
        self.colours = {}
        for key, label, visible, colour in (
            ("element", "01 BSA Components", True, None),
            ("axis", "02 BSA Centrelines", True, None),
            ("envelope", "03 BSA Straight runs", True, (62, 147, 161)),
            ("port", "04 BSA Connectors", True, (197, 101, 40)),
            ("space", "05 BSA Spaces", show_rooms, (204, 220, 223)),
            ("unknown", "06 BSA Unlocated profiles", False, None),
            ("unit", "07 BSA Equipment envelopes", True, (69, 92, 117)),
            ("terminal", "08 BSA Terminal envelopes", True, (105, 163, 187)),
            ("return", "09 BSA Return terminal envelopes", True, (172, 128, 94)),
            ("building", "10 BSA Walls columns and railings", True, (225, 223, 217)),
            ("reference", "11 BSA Opening and stair extents", False, (187, 205, 214)),
        ):
            self.tags[key] = _layer(api, document, label, visible)
            if colour:
                self.colours[key] = _colour(api, document, label, colour)

        if show_glazing:
            shell = self.colours["space"]
            api.call("MaterialSetOpacity", shell, c.c_double(0.25))
            api.call("MaterialSetUseOpacity", shell, c.c_bool(True))
            label = "12 BSA Net glazing"
            self.tags["glazing"] = _layer(api, document, label, True)
            self.colours["glazing"] = _colour(api, document, label, (63, 140, 192))

    def style(self, ref, kind):
        obj = drawing(self.api, ref)
        self.api.call("DrawingElementSetLayer", obj, self.tags[kind])
        if kind in self.colours:
            self.api.call("DrawingElementSetMaterial", obj, self.colours[kind])


def tag_name(api, ref, kind="Group"):
    return api.text("LayerGetName", api.ref("DrawingElementGetLayer", drawing(api, ref, kind)))


def _points(model):
    for e in model.elements:
        if e.origin_m:
            yield e.origin_m
        yield from e.axis_m
        if e.box:
            for x, y, z in corners(e):
                yield (x, y, z)
                yield (x, y, z + e.box.size_m[2])
        for p in e.ports:
            if p.origin_m:
                yield p.origin_m
    for room in (*model.spaces, *model.architecture):
        for ring in room.loops_m:
            for point in ring:
                yield point
                x, y, z = point
                yield (x, y, z + (room.height_m or 0.0))


def camera(api, document, model):
    points = list(_points(model))
    if not points:
        return
    axes = tuple(zip(*points, strict=True))
    span = max(1.0, dist(tuple(map(min, axes)), tuple(map(max, axes))))
    centre = tuple((min(row) + max(row)) * 0.5 for row in axes)
    eye = tuple(p + span * d for p, d in zip(centre, (0.75, -1.25, 1.05), strict=True))
    camera = api.ref("ModelGetCamera", document)
    api.call(
        "CameraSetOrientation",
        camera,
        byref(Point.metres(eye)),
        byref(Point.metres(centre)),
        byref(Point(0, 0, 1)),
    )
    api.call("CameraSetOrthographicFrustumHeight", camera, c.c_double(span * 1.08 / INCH))
