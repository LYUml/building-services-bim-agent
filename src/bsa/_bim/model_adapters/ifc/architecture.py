"""Tagged IFC4 geometry for host context, distinct from thermal spaces and services."""

from ...readback import ArchitecturalPart
from . import shapes
from .properties import attributes, properties

CLASSES = {
    "wall": "IfcWall",
    "column": "IfcColumn",
    "obstacle": "IfcBuildingElementProxy",
    "railing": "IfcRailing",
    "window_opening": "IfcVirtualElement",
    "door_opening": "IfcVirtualElement",
    "stair_zone": "IfcVirtualElement",
}


def make(writer, part):
    base = part.loops_m[0][0]
    item = writer.m.create_entity(
        CLASSES[part.kind],
        GlobalId=writer.gid("architecture", part.uid),
        Name=part.kind.replace("_", " ").title() + " " + part.source_uid,
        Description="Survey reference volume" if part.is_reference else "Coordination geometry",
        ObjectType=part.kind,
        Tag=part.source_uid,
        ObjectPlacement=writer.geom.placement(base, parent=writer.building.ObjectPlacement),
        Representation=writer.geom.space(part, base),
    )
    attributes(
        writer.m, item, dict(UID=part.uid, SourceUID=part.source_uid, PartKind=part.kind), gid=writer.gid
    )
    return item


def read(model, metadata, scale, native):
    result = []
    expected = metadata.get("ArchitecturalParts", 0)
    if type(expected) is not int or expected < 0:
        raise ValueError("Invalid IFC architectural part count")
    for cls in sorted(set(CLASSES.values())):
        for item in model.by_type(cls):
            props = properties(item)
            if not props or cls == "IfcBuildingElementProxy" and "PartKind" not in props:
                continue
            uid, kind, source = props["UID"], props["PartKind"], props["SourceUID"]
            if (
                uid in native
                or item.is_a() != CLASSES.get(kind)
                or item.ObjectType != kind
                or item.Tag != source
            ):
                raise ValueError("Inconsistent IFC architectural part identity")
            native[uid] = dict(global_id=item.GlobalId, kind=cls, source_uid=source)
            loops, height = shapes.room(
                item, shapes.placement(item, scale), scale, strict=True, native=native[uid]
            )
            result.append(
                ArchitecturalPart(uid=uid, kind=kind, source_uid=source, loops_m=loops, height_m=height)
            )
    if len(result) != expected:
        raise ValueError("Missing or unexpected IFC architectural parts")
    if len({x["global_id"] for x in native.values()}) != len(native):
        raise ValueError("Repeated IFC architectural GlobalId")
    return tuple(result)
