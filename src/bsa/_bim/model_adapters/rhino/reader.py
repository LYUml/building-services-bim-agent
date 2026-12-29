"""Read native points, curves and extrusions. Resolve links through 3DM object UUIDs."""

from collections import defaultdict

from ...readback import ArchitecturalPart, Element, Model, Port, envelopes
from ...readback.footprints import require_separate
from ...readback.primitives import body_spec, ensure_writable
from ...source_refs import file_hash
from ..base import Observation
from . import glazing, rooms
from .attributes import (
    BUILDING,
    DOCUMENT,
    FRAME,
    PROFILE,
    coords,
    engine,
    read_tags,
    vertices,
)
from .geometry import check_envelope


def _layer(doc, obj):
    layer = doc.Layers.FindIndex(obj.Attributes.LayerIndex)
    return layer.Name if layer else ""


def _position(r, doc, obj, scale, data):
    if not isinstance(obj.Geometry, r.Point):
        raise ValueError("3DM components and connectors require native points")
    pos = coords(obj.Geometry.Location, scale)
    located = data.pop("located")
    if located is True:
        return pos
    if located is not False or any(pos) or _layer(doc, obj) != "BSA-UNPLACED":
        raise ValueError("Changed 3DM placeholder for unlocated object")
    return None


def _port(r, doc, obj, scale, data, refs):
    peer = data.pop("peer", None)
    if peer is not None and peer not in refs:
        raise ValueError("Unresolved 3DM port UUID")
    for field in ("width_axis", "normal", "size_m"):
        if field in data:
            data[field] = tuple(data[field])
    return Port(origin_m=_position(r, doc, obj, scale, data), peers=(refs[peer],) if peer else (), **data)


def _components(r, doc, groups, native, scale):
    owners = groups["element"]
    attached = defaultdict(list)
    refs = {}
    for guid, (obj, data) in groups["port"].items():
        owner = data.pop("owner")
        if owner not in owners:
            raise ValueError("Orphan 3DM port")
        refs[guid] = owners[owner][1]["uid"], data["id"]
        attached[owner].append((obj, data))
    axes, bodies = groups["axis"], groups["body"]
    if (axes.keys() | bodies.keys()) - owners.keys():
        raise ValueError("Orphan 3DM axis or envelope")
    result = []
    for guid, (obj, fields) in owners.items():
        values = dict(fields)
        port_count = values.pop("port_count")
        if (
            values.pop("axis") is not (guid in axes)
            or values.pop("body") is not (guid in bodies)
            or type(port_count) is not int
            or port_count != len(attached[guid])
        ):
            raise ValueError("Missing or extra 3DM axis, envelope or connector")
        axis = vertices(axes[guid].Geometry, scale, closed=False) if guid in axes else ()
        ports = tuple(_port(r, doc, item, scale, data, refs) for item, data in attached[guid])
        allocation = envelopes.extract(values)
        part = Element(
            box=allocation, origin_m=_position(r, doc, obj, scale, values), axis_m=axis, ports=ports, **values
        )
        if (body_spec(part) is not None) != (guid in bodies):
            raise ValueError("Missing or unexpected Rhino envelope")
        if guid in bodies:
            check_envelope(r, bodies[guid].Geometry, body_spec(part), scale)
        native[part.uid] = dict(
            id=guid,
            axis=str(axes[guid].Attributes.Id) if guid in axes else None,
            body=str(bodies[guid].Attributes.Id) if guid in bodies else None,
            ports={data["id"]: str(item.Attributes.Id) for item, data in attached[guid]},
        )
        result.append(part)
    return tuple(result)


def _objects(r, doc, tagged, scale):
    groups = defaultdict(dict)
    native, spaces, shapes, parts = {}, {}, [], []
    ignored = 0
    for obj in doc.Objects:
        attr = obj.Attributes
        guid = str(attr.Id)
        fields = read_tags(attr)
        if not tagged and fields:
            raise ValueError("3DM user data missing document profile")
        if attr.IsInstanceDefinitionObject or attr.ActiveSpace != r.ActiveSpace.ModelSpace:
            if fields:
                raise ValueError("3DM exchange data must be in model space")
            ignored += 1
            continue
        if not tagged:
            layer = _layer(doc, obj).upper()
            if layer == glazing.LAYER:
                groups["glazing"][guid] = (obj, None)
                continue
            if layer == "A-VOID":
                raise ValueError("Use an inner extrusion profile for room voids")
            if layer != "A-ROOM":
                ignored += 1
                continue
            kind, uid, fields = None, "rhino-" + guid, None
        elif not fields:
            if _layer(doc, obj).upper() == glazing.LAYER:
                raise ValueError("Missing 3DM glazing identity")
            ignored += 1
            continue
        else:
            kind = fields.pop("kind")
            if (kind == "glazing") != (_layer(doc, obj).upper() == glazing.LAYER):
                raise ValueError("Unexpected 3DM glazing layer")
            if kind in ("element", "port", "glazing"):
                groups[kind][guid] = (obj, fields)
                continue
            if kind in ("axis", "body"):
                owner = fields.pop("owner")
                if owner in groups[kind] or fields:
                    raise ValueError("Duplicate or malformed 3DM axis or envelope")
                groups[kind][owner] = obj
                continue
            if kind == "architecture":
                source_uid = fields.pop("source_uid")
                part_kind = fields.pop("part_kind")
                uid = fields.pop("uid")
                profile, shape = rooms.read(r, obj.Geometry, uid, scale, kind="room", data=fields)
                parts.append(ArchitecturalPart.from_profile(profile, kind=part_kind, source_uid=source_uid))
                native[uid] = dict(id=guid, geometric_area_m2=shape.area)
                continue
            if kind not in ("room", "outline"):
                raise ValueError("Unknown 3DM object type")
            uid = fields.pop("uid")
        if uid in spaces:
            raise ValueError("Duplicate 3DM room")
        room, shape = rooms.read(r, obj.Geometry, uid, scale, kind=kind, data=fields)
        spaces[uid] = room
        shapes.append(shape)
        native[uid] = dict(id=guid, geometric_area_m2=shape.area)
    if not tagged:
        if not spaces:
            raise ValueError("Expected a BSA 3DM or closed linear A-ROOM profiles")
        require_separate(list(spaces.values()), shapes)
    return groups, native, tuple(spaces.values()), tuple(parts), ignored


def read(source, *, frame, host):
    r = engine()
    doc = r.File3dm.Read(str(source))
    if not doc:
        raise ValueError("Cannot open 3DM file")
    units = doc.Settings.ModelUnitSystem
    if units not in (
        r.UnitSystem.Meters,
        r.UnitSystem.Millimeters,
        r.UnitSystem.Centimeters,
        r.UnitSystem.Feet,
        r.UnitSystem.Inches,
    ):
        raise ValueError("Select 3DM geometry in m, mm, cm, ft or in")
    scale = r.UnitSystem.UnitScale(units, r.UnitSystem.Meters)
    profile = doc.Strings[DOCUMENT]
    if profile and (profile != PROFILE or doc.Strings[FRAME] != frame):
        raise ValueError("Unexpected 3DM profile or coordinate frame")
    groups, native, spaces, parts, ignored = _objects(r, doc, bool(profile), scale)
    if (doc.Strings[BUILDING] or "0") != str(len(parts)):
        raise ValueError("Missing or unexpected 3DM architectural profiles")
    elements = _components(r, doc, groups, native, scale)
    panes = glazing.read(r, doc, groups["glazing"], spaces, native, scale, tagged=bool(profile))
    model = Model(frame=frame, elements=elements, spaces=spaces, architecture=parts, glazing=panes)
    ensure_writable(model)
    return Observation(
        model,
        dict(
            source_sha256=file_hash(source),
            length_scale_m=scale,
            version=doc.ArchiveVersion,
            ignored_objects=ignored,
            **({"measured_glazing_faces": len(panes)} if panes else {}),
            profile=profile or None,
            swept_envelopes_checked=len(groups["body"]),
        ),
        native,
        (
            "3DM points and extrusion geometry with user attributes. Connector axes and duties must be updated separately after edits. No Rhino UI acceptance.",
        )
        if profile
        else (
            "Untagged 3DM. Only vertical A-ROOM extrusions and A-GLAZ quadrilaterals. No inferred network."
            if panes
            else "Untagged 3DM. Only A-ROOM model-space polylines and vertical extrusions. No inferred network.",
        ),
    )
