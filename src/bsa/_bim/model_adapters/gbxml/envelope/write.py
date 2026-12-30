"""An outward gross boundary for every shell patch and explicit net window faces."""

from xml.etree.ElementTree import SubElement

from ....readback import glazing
from ....room_envelope import faces
from .. import writer
from ..profile import ENVELOPE, ENVELOPE_VERSION
from .spec import FRACTIONS, GLASS, PHYSICAL, ROLES


def _opaque(root, role, assembly):
    construction = SubElement(root, "Construction", id="C-" + role)
    SubElement(construction, "Description").text = assembly["source"]
    for index, data in enumerate(assembly["layers"], 1):
        suffix = f"{role}-{index}"
        SubElement(construction, "LayerId", layerIdRef="L-" + suffix)
        layer = SubElement(root, "Layer", id="L-" + suffix)
        SubElement(layer, "MaterialId", materialIdRef="M-" + suffix)
        mat = SubElement(root, "Material", id="M-" + suffix)
        SubElement(mat, "Name").text = data["name"]
        SubElement(mat, "Description").text = data["source"]
        SubElement(mat, "Roughness", value=data["roughness"])
        for key, (name, unit) in PHYSICAL.items():
            SubElement(mat, name, unit=unit).text = writer._decimal(data[key])
        for key, kind in FRACTIONS.items():
            SubElement(mat, "Absorptance", unit="Fraction", type=kind).text = writer._decimal(data[key])


def _window(root, wall, index, uid, placement, data):
    ref = f"Glass-{index}"
    glass = SubElement(root, "WindowType", id=ref)
    SubElement(glass, "Description").text = data["source"]
    for key, (name, attrs) in GLASS.items():
        SubElement(glass, name, **attrs).text = writer._decimal(data[key])
    pane = SubElement(
        wall,
        "Opening",
        id=f"Opening-{index}",
        openingType=data["opening_type"],
        coordinatesAbsolute="true",
        windowTypeIdRef=ref,
    )
    writer._loop(SubElement(pane, "PlanarGeometry", unit="Meters"), placement["polygon_m"])
    SubElement(pane, "CADObjectId").text = uid


def write(model, target, *, host, settings):
    root, campus, building = writer.document(
        model, profile=ENVELOPE, version=ENVELOPE_VERSION, description=settings["basis"]
    )
    building.find("Space").set("zoneIdRef", "Zone-1")
    SubElement(root, "Zone", id="Zone-1")
    for role in ROLES:
        _opaque(root, role, settings["opaque_constructions"][role])
    walls = {}
    room = model.spaces[0]
    for i, role, points in faces(room):
        face = SubElement(
            campus,
            "Surface",
            id=f"Surface-{i + 1}",
            surfaceType=ROLES[role],
            constructionIdRef="C-" + role,
            exposedToSun="false" if role == "floor" else "true",
        )
        SubElement(face, "AdjacentSpaceId", spaceIdRef="Space-1")
        writer._loop(SubElement(face, "PlanarGeometry", unit="Meters"), points)
        walls[i] = face
    placed = glazing.locate(model)[room.uid]
    for index, uid in enumerate(sorted(placed), 1):
        item = placed[uid]
        _window(root, walls[item["face"]], index, uid, item, settings["windows"][uid])
    writer.save(root, target)
