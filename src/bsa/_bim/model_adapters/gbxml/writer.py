"""Emit real outward-oriented ClosedShell faces, with a separate wall for every shaft edge."""

from decimal import Decimal
from xml.etree.ElementTree import Element, ElementTree, SubElement, indent

from ...readback.footprints import polygon
from ...readback.prism_faces import surfaces
from .profile import ENVELOPE, FRAME, LIMIT_AREA, NS, NUMBER, PROFILE, VERSION


def _decimal(value):
    return format(Decimal(str(value)), "f")


def _loop(shell, points):
    loop = SubElement(shell, "PolyLoop")
    for point in points:
        xyz = SubElement(loop, "CartesianPoint")
        for x in point:
            SubElement(xyz, "Coordinate").text = _decimal(x)


def _room(parent, index, space, *, canonical=False):
    if space.height_m is None:
        raise ValueError("gbXML output requires a measured, uniform height: " + space.uid)
    shape, _ = polygon(space)
    if canonical:
        shape = shape.normalize()
    floor = space.loops_m[0][0][2]
    if space.area_m2 is not None and abs(space.area_m2 - shape.area) > LIMIT_AREA:
        raise ValueError("gbXML room area differs from its measured boundary: " + space.uid)
    room = SubElement(parent, "Space", id=f"Space-{index}")
    if space.name is not None:
        SubElement(room, "Name").text = space.name
    if space.number is not None:
        SubElement(room, "Description").text = NUMBER + space.number
    SubElement(room, "Area", unit="SquareMeters").text = _decimal(shape.area)
    SubElement(room, "Volume", unit="CubicMeters").text = _decimal(shape.area * space.height_m)
    geometry = SubElement(room, "ShellGeometry", id=f"Shell-{index}", unit="Meters")
    shell = SubElement(geometry, "ClosedShell")
    for _, points in surfaces(shape, floor, floor + space.height_m):
        _loop(shell, points)
    SubElement(room, "CADObjectId").text = space.uid
    return shape.area


def document(model, *, profile=PROFILE, version=VERSION, description=None):
    if not model.spaces:
        raise ValueError("gbXML requires at least one measured room")
    root = Element(
        "gbXML",
        xmlns=NS,
        id=profile,
        version=version,
        lengthUnit="Meters",
        areaUnit="SquareMeters",
        volumeUnit="CubicMeters",
        temperatureUnit="C",
        useSIUnitsForResults="true",
    )
    campus = SubElement(root, "Campus", id="Campus-1")
    SubElement(campus, "Description").text = FRAME + model.frame
    building = SubElement(campus, "Building", id="Building-1", buildingType="Unknown")
    SubElement(building, "Description").text = (
        description or "Room geometry only. Area sums selected floor footprints."
    )
    area = SubElement(building, "Area", unit="SquareMeters")
    rooms = sorted(model.spaces, key=lambda s: s.uid)
    area.text = _decimal(
        sum(_room(building, i, s, canonical=profile == ENVELOPE) for i, s in enumerate(rooms, 1))
    )
    return root, campus, building


def save(root, target):
    indent(root)
    with target.open("xb") as stream:
        ElementTree(root).write(stream, encoding="UTF-8", xml_declaration=True)


def write(model, target, *, host):
    root, _, _ = document(model)
    save(root, target)
