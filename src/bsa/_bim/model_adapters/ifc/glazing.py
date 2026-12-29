"""Bounded 3D survey annotations. No window product or construction is inferred."""

from math import dist

from ...readback import Glazing
from ...readback.glazing import locate
from ...readback.sections import delta
from . import shapes
from .geometry import ORIGIN
from .properties import attributes, properties

TAG = "BSA_NET_GLAZING"


def _annotation(writer, room, space, uid, points):
    model, geom = writer.m, writer.geom
    a, b, c, _ = points
    dx, dy, _ = delta(b, a)
    w, h = dist(a, b), dist(b, c)
    boundary = geom.polyline([(0, 0), (w, 0), (w, h), (0, h), (0, 0)])
    plane = model.createIfcPlane(geom.frame(ORIGIN))
    patch = model.createIfcCurveBoundedPlane(plane, boundary, [])
    rep = geom.representation("Annotation", "GeometricSet", model.createIfcGeometricSet([patch]))
    item = model.create_entity(
        "IfcAnnotation",
        GlobalId=writer.gid("glazing", uid),
        Name=uid,
        Description="Measured net glass boundary",
        ObjectType=TAG,
        ObjectPlacement=geom.placement(
            delta(a, space.loops_m[0][0]), parent=room.ObjectPlacement, normal=(dy, -dx, 0), width=(dx, dy, 0)
        ),
        Representation=model.createIfcProductDefinitionShape(None, None, [rep]),
    )
    attributes(model, item, dict(UID=uid, SpaceUID=space.uid), gid=writer.gid)
    return item


def make(writer, model, rooms):
    measured = locate(model)
    for space in model.spaces:
        panes = measured.get(space.uid)
        if not panes:
            continue
        host = rooms[space.uid]
        items = [_annotation(writer, host, space, uid, w["polygon_m"]) for uid, w in panes.items()]
        writer.m.createIfcRelContainedInSpatialStructure(
            writer.gid("glazing-containment", space.uid), None, None, None, items, host
        )


def _vertices(item, scale):
    from ifcopenshell.util.placement import get_axis2placement

    matrix = shapes.placement(item, scale)
    reps = getattr(item.Representation, "Representations", ())
    if (
        matrix is None
        or len(reps) != 1
        or reps[0].RepresentationIdentifier != "Annotation"
        or reps[0].RepresentationType != "GeometricSet"
        or len(reps[0].Items) != 1
    ):
        raise ValueError("Expected a placed IFC net glazing annotation")
    group = reps[0].Items[0]
    if group.is_a() != "IfcGeometricSet" or len(group.Elements) != 1:
        raise ValueError("Expected one IFC net glass patch")
    plane = group.Elements[0]
    if (
        not plane.is_a("IfcCurveBoundedPlane")
        or plane.InnerBoundaries
        or not plane.OuterBoundary.is_a("IfcPolyline")
    ):
        raise ValueError("Expected a bounded plane without holes for IFC glazing")
    coords = [p.Coordinates for p in plane.OuterBoundary.Points]
    if len(coords) != 5 or coords[0] != coords[-1] or any(len(p) != 2 for p in coords):
        raise ValueError("Expected a closed four-edge plane boundary for IFC glazing")
    placement = matrix @ get_axis2placement(plane.BasisSurface.Position)
    return [shapes.world(placement, scale, p) for p in coords[:-1]]


def read(model, metadata, scale, native, spaces):
    expected = metadata.get("NetGlazingFaces", 0)
    if type(expected) is not int or expected < 0:
        raise ValueError("Invalid IFC net glazing face count")
    result = []
    owners = {native[s.uid]["global_id"]: s for s in spaces}
    for item in model.by_type("IfcAnnotation"):
        if item.ObjectType not in (TAG, "A-GLAZ"):
            continue
        relations = getattr(item, "ContainedInStructure", ())
        if len(relations) != 1 or relations[0].RelatingStructure.GlobalId not in owners:
            raise ValueError("IFC glazing must belong to exactly one measured space")
        room = relations[0].RelatingStructure
        space = owners[room.GlobalId]
        if metadata:
            props = properties(item)
            if (
                item.ObjectType != TAG
                or props != {"UID": item.Name, "SpaceUID": space.uid}
                or getattr(item.ObjectPlacement, "PlacementRelTo", None) != room.ObjectPlacement
            ):
                raise ValueError("Inconsistent IFC glazing identity or parent placement")
        pane = Glazing.measured(item.Name, _vertices(item, scale), (space,))
        if pane.uid in native or not item.GlobalId:
            raise ValueError("Invalid or repeated IFC glazing identity")
        native[pane.uid] = dict(
            kind=item.is_a(), global_id=item.GlobalId, space_uid=space.uid, measured_net_m2=pane.area_m2
        )
        result.append(pane)
    if metadata and len(result) != expected:
        raise ValueError("Missing or unexpected IFC glazing faces")
    if result and len({n["global_id"] for n in native.values()}) != len(native):
        raise ValueError("Duplicate IFC glazing GlobalId")
    return tuple(result)
