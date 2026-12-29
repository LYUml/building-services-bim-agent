"""Common namespace, profile names and dimensional checks."""

from math import isfinite

NS = "http://www.gbxml.org/schema"
ROOT = "{" + NS + "}gbXML"
PROFILE = "BSA-RoomShell-1"
ENVELOPE = "BSA-RoomEnvelope-1"
FRAME = "Coordinate frame = "
NUMBER = "Room number = "
VERSION = "6.01"
ENVELOPE_VERSION = "7.03"
LIMIT_AREA = 0.02
LIMIT_VOLUME = 0.02
UNITS = {
    "Kilometers": 1000.0,
    "Meters": 1.0,
    "Centimeters": 0.01,
    "Millimeters": 0.001,
    "Miles": 1609.344,
    "Yards": 0.9144,
    "Feet": 0.3048,
    "Inches": 0.0254,
}


def measure(index, space, native):
    from ...readback.footprints import polygon

    return polygon(space)[0], space.loops_m[0][0][2], space.height_m


def q(name):
    return "{" + NS + "}" + name


def scale(unit, power):
    prefix = {1: "", 2: "Square", 3: "Cubic"}[power]
    if not unit or not unit.startswith(prefix) or unit[len(prefix) :] not in UNITS:
        raise ValueError(f"Unsupported or missing gbXML unit: {unit}")
    return UNITS[unit[len(prefix) :]] ** power


def one(obj, name, *, required=False):
    items = obj.findall(q(name))
    if len(items) > 1 or (required and not items):
        raise ValueError("Expected one gbXML " + name)
    return items[0] if items else None


def text(obj, name, *, required=False):
    item = one(obj, name, required=required)
    value = item.text if item is not None else None
    if required and not (value and value.strip()):
        raise ValueError("Missing gbXML " + name)
    return value if value and value.strip() else None


def value(node, factor):
    if len(node) or node.text is None:
        raise ValueError("Expected a numeric gbXML value")
    x = float(node.text) * factor
    if not isfinite(x):
        raise ValueError("Non-finite gbXML number")
    return x


def coordinates(face, factor):
    if face.tag != q("PolyLoop"):
        raise ValueError("Expected gbXML PolyLoop")
    points = []
    for point in face:
        if (
            point.tag != q("CartesianPoint")
            or len(point) != 3
            or any(n.tag != q("Coordinate") for n in point)
        ):
            raise ValueError("Expected three gbXML coordinates per point")
        points.append(tuple(value(n, factor) for n in point))
    return points
