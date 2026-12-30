"""Inspect ownership, identity, real sensor locations, units and all coloured triangles."""

from ....readback import result_fields
from .. import glazing
from . import geometry, schema


def _units(model):
    from ifcopenshell.util.unit import get_project_unit

    for kind, name in (("LENGTHUNIT", "METRE"), ("AREAUNIT", "SQUARE_METRE")):
        unit = get_project_unit(model, kind)
        if not unit or unit.is_a() != "IfcSIUnit" or unit.Name != name or unit.Prefix:
            raise ValueError("IFC workplanes require metres and square metres")


def _selection(model):
    _units(model)
    (project,) = model.by_type("IfcProject")
    (context,) = project.RepresentationContexts
    (room,) = model.by_type("IfcSpace")
    (group,) = model.by_type("IfcGroup")
    info = schema.get(group, schema.FIELD_SET)
    if (
        group.ObjectType != schema.GROUP
        or group.GlobalId != schema.identity(info)
        or group.Name != schema.title(info)
    ):
        raise ValueError("Missing or changed IFC result group")
    (relation,) = group.IsGroupedBy
    members = relation.RelatedObjects
    items = set(model.by_type("IfcAnnotation"))
    panes = {item for item in items if item.ObjectType == glazing.TAG}
    if (
        relation.GlobalId != schema.identity(info, "assign")
        or len(set(members)) != len(members)
        or set(members) != items - panes
    ):
        raise ValueError("Incomplete or extra IFC result group members")
    return info, members, context, room


def extract(model):
    import ifcopenshell.geom

    info, members, context, room = _selection(model)
    options = ifcopenshell.geom.settings()
    options.set("use-world-coords", True)
    cells = []
    ids = {}
    count = 0
    for item in members:
        if item.ObjectType != schema.CELL:
            raise ValueError("Unknown annotation mixed with result cells")
        values = schema.get(item, schema.CELL_SET)
        data = result_fields.cell(values, info)
        sensor = data["sensor"]
        if sensor != item.Name or sensor in ids or item.GlobalId != schema.identity(info, "sensor", sensor):
            raise ValueError("IFC sensor identity changed")
        (owner,) = item.ContainedInStructure
        if (
            owner.RelatingStructure != room
            or owner.GlobalId != schema.identity(info, "contain")
            or getattr(item.ObjectPlacement, "PlacementRelTo", None) != room.ObjectPlacement
        ):
            raise ValueError("IFC result is outside the assigned room")
        observation, n = geometry.measure(item, data["point_m"], context, options)
        count += n
        ids[sensor] = item.GlobalId
        cells.append(dict(**data, **observation))
    return dict(field=info, cells=cells), ids, count
