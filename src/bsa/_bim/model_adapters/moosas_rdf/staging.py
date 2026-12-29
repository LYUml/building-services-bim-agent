"""Temporary labelled polygons for the MoosasPy topology converter.

Surface type names in this private intermediate file select face roles in the
upstream mapper. Drop them from the exported graph. No party wall, construction
or exposure can be inferred from an isolated room outline.
"""

from xml.etree.ElementTree import Element, ElementTree, SubElement

from ...readback.codec import dump_json
from ...readback.footprints import polygon
from ...readback.prism_faces import surfaces

LABELS = {"wall": "InteriorWall", "floor": "InteriorFloor", "ceiling": "Ceiling"}
MAX_AREA_ERROR_M2 = 0.02


def _polyloop(parent, points):
    loop = SubElement(SubElement(parent, "PlanarGeometry"), "PolyLoop")
    for p in points:
        vertex = SubElement(loop, "CartesianPoint")
        for coord in p:
            SubElement(vertex, "Coordinate").text = str(coord)


def prepare(job, model, *, openings=None):
    """Insert only separately validated, face-bound openings for a single room."""
    pending = dict(openings or {})
    if pending and len(model.spaces) != 1:
        raise ValueError("Explicit MOOSAS openings require a single room")
    if not model.spaces:
        raise ValueError("MOOSAS RDF requires one or more bounded rooms")
    root = Element(
        "gbXML",
        xmlns="http://www.gbxml.org/schema",
        version="6.01",
        lengthUnit="Meters",
        areaUnit="SquareMeters",
        volumeUnit="CubicMeters",
        temperatureUnit="C",
    )
    campus = SubElement(root, "Campus", id="Site")
    building = SubElement(campus, "Building", id="Selected")
    records = {}
    for j, space in enumerate(sorted(model.spaces, key=lambda s: s.uid), 1):
        if space.height_m is None:
            raise ValueError("MOOSAS RDF requires a measured uniform room height: " + space.uid)
        shape, _ = polygon(space)
        if space.area_m2 is not None and abs(space.area_m2 - shape.area) > MAX_AREA_ERROR_M2:
            raise ValueError("Room area differs from boundary: " + space.uid)
        floor = space.loops_m[0][0][2]
        key = f"Space-{j}"
        node = SubElement(building, "Space", id=key)
        if space.name:
            SubElement(node, "Name").text = space.name
        SubElement(node, "Area").text = str(shape.area)
        SubElement(node, "Volume").text = str(shape.area * space.height_m)
        for k, (role, points) in enumerate(surfaces(shape, floor, floor + space.height_m)):
            face = SubElement(campus, "Surface", id=f"face-{key}-{k}", surfaceType=LABELS[role])
            SubElement(face, "AdjacentSpaceId", spaceIdRef=key)
            _polyloop(face, points)
            if role == "wall":
                for uid, record in list(pending.items()):
                    if record["face"] == k:
                        window = SubElement(face, "Opening", id=uid, openingType="OperableWindow")
                        _polyloop(window, record["polygon_m"])
                        del pending[uid]
        records[key] = dict(uid=space.uid, number=space.number, name=space.name, boundary=shape.wkt)
    if pending:
        raise ValueError("Unmatched MOOSAS openings")
    with (job / "surfaces.gbxml").open("xb") as stream:
        ElementTree(root).write(stream, encoding="utf8", xml_declaration=True)
    dump_json(job / "mapping.json", dict(frame=model.frame, spaces=records))
