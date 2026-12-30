"""3D annotation geometry, attached to one space. Analytical patches have no thickness."""

from ....readback import result_fields, result_mesh
from ....readback.sections import delta
from ..geometry import ORIGIN
from . import schema


def _style(m, rgb):
    colour = m.createIfcColourRgb(None, *(v / 255.0 for v in rgb))
    shade = m.createIfcSurfaceStyleShading(colour, 0.0)
    return m.createIfcSurfaceStyle("BSA " + bytes(rgb).hex(), "BOTH", [shade])


def _cell(writer, room, base, field, row, style):
    m, geom = writer.m, writer.geom
    sensor = row["point_m"]
    surfaces = []
    # In 0.8.5 an inner boundary of an annotation can be tessellated as
    # another filled face. Partition holes explicitly and verify the mesh.
    for ring in result_mesh.facets(row):
        path = geom.polyline(delta(p, sensor)[:2] for p in [*ring, ring[0]])
        plane = m.createIfcPlane(geom.frame(ORIGIN))
        surfaces.append(m.createIfcCurveBoundedPlane(plane, path, []))
    group = m.createIfcGeometricSet(surfaces)
    m.createIfcStyledItem(group, [style], None)
    shape = geom.representation("Annotation", "GeometricSet", group)
    item = m.create_entity(
        "IfcAnnotation",
        GlobalId=schema.identity(field, "sensor", row["sensor"]),
        Name=row["sensor"],
        ObjectType=schema.CELL,
        ObjectPlacement=geom.placement(delta(sensor, base), parent=room.ObjectPlacement),
        Representation=m.createIfcProductDefinitionShape(None, None, [shape]),
    )
    schema.put(writer, item, schema.CELL_SET, result_fields.reading(row, field))
    return item


def populate(writer, space, grid):
    m, info = writer.m, grid["field"]
    (room,) = m.by_type("IfcSpace")
    field = m.create_entity(
        "IfcGroup", GlobalId=schema.identity(info), Name=schema.title(info), ObjectType=schema.GROUP
    )
    schema.put(writer, field, schema.FIELD_SET, result_fields.describe(info))
    styles = {}
    members = []
    for row in grid["cells"]:
        rgb = tuple(row["rgb"])
        if rgb not in styles:
            styles[rgb] = _style(m, rgb)
        members.append(_cell(writer, room, space.loops_m[0][0], info, row, styles[rgb]))
    m.createIfcRelAssignsToGroup(schema.identity(info, "assign"), None, None, None, members, None, field)
    m.createIfcRelContainedInSpatialStructure(
        schema.identity(info, "contain"), None, None, None, members, room
    )
