"""One Rhino attribute per observed field. Coordinates come from real objects."""

import json
from importlib.metadata import version

from ...readback import envelopes

PROFILE = "bsa.3dm/1"
PREFIX = "BSA."
DOCUMENT = "BSA:Profile"
FRAME = "BSA:Frame"
BUILDING = "BSA:ArchitecturalParts"
ELEMENT = ("mark", "role", "fitting", "flow_l_s", "length_m")
PORT = (
    "id",
    "normal",
    "width_axis",
    "shape",
    "size_m",
    "service",
    "system",
    "direction",
    "connected",
    "flow_l_s",
    "assigned_l_s",
)
ROOM = ("number", "name", "area_m2")
TEXT = {
    *envelopes.TEXT,
    "part_kind",
    "source_uid",
    "kind",
    "uid",
    "owner",
    "peer",
    "mark",
    "role",
    "fitting",
    "shape",
    "service",
    "system",
    "direction",
    "id",
    "number",
    "name",
}


def engine():
    import rhino3dm

    if version("rhino3dm") != "8.32.1":
        raise ValueError("Use the pinned rhino3dm 8.32.1 distribution")
    return rhino3dm


def tag(attributes, kind, record, keys=(), **extra):
    values = dict(kind=kind, **{key: getattr(record, key) for key in keys}, **extra)
    for name, value in values.items():
        if value is not None:
            encoded = value if name in TEXT else json.dumps(value, allow_nan=False)
            if not attributes.SetUserString(PREFIX + name, encoded):
                raise ValueError("Cannot write Rhino attribute " + name)
    return attributes


def read_tags(attributes):
    fields = {}
    for key, value in attributes.GetUserStrings():
        if not key.startswith(PREFIX):
            continue
        name = key[len(PREFIX) :]
        if name in fields or name not in {
            *ELEMENT,
            *envelopes.FIELDS,
            "part_kind",
            "source_uid",
            *PORT,
            *ROOM,
            "kind",
            "uid",
            "owner",
            "peer",
            "located",
            "order",
            "reversed",
            "repeated",
            "axis",
            "body",
            "port_count",
        }:
            raise ValueError("Unexpected 3DM field: " + name)
        fields[name] = value if name in TEXT else json.loads(value)
    return fields


def coords(p, scale=1):
    return (p.X * scale, p.Y * scale, p.Z * scale)


def vertices(curve, scale, *, closed):
    if not hasattr(curve, "TryGetPolyline") or not curve.IsValid or curve.IsClosed != closed:
        raise ValueError("Expected an intact linear 3DM curve")
    line = curve.TryGetPolyline()
    if line is None:
        raise ValueError("A curved 3DM edge needs a separate linear survey")
    points = tuple(coords(p, scale) for p in line)
    if closed and (len(points) < 4 or points[0] != points[-1]):
        raise ValueError("Expected a closed 3DM room profile")
    return points[:-1] if closed else points
