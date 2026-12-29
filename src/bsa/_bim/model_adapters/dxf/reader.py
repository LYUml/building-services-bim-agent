"""Read CAD world coordinates and follow actual entity handles, never annotation text."""

from collections import defaultdict
from math import dist

from ...readback import ArchitecturalPart, Element, Model, Port, envelopes
from ...source_refs import file_hash
from ..base import Observation
from . import glazing
from .rooms import external, ring, room
from .tags import APP, BUILDING, engine, read_tags


def _position(entity, data, scale):
    if entity.dxftype() != "POINT":
        raise ValueError("Expected a native DXF point for observed position")
    coords = tuple(v * scale for v in entity.dxf.location)
    if data.pop("located"):
        return coords
    if any(coords) or entity.dxf.layer != "BSA-UNPLACED":
        raise ValueError("Changed placeholder for an unobserved DXF position")
    return None


def _ports(entries, handles, scale, info):
    ports = []
    for entity, data in entries:
        first = data.pop("first_m", None)
        second = data.pop("second_m", None)
        if first is None and second is not None:
            raise ValueError("DXF port has only a second size")
        ref = data.pop("peer", None)
        if ref is not None and ref not in handles:
            raise ValueError("Dangling DXF peer handle")
        info["ports"][data["id"]] = entity.dxf.handle
        ports.append(
            Port(
                origin_m=_position(entity, data, scale),
                size_m=tuple(v for v in (first, second) if v is not None),
                peers=(handles[ref],) if ref is not None else (),
                **data,
            )
        )
    return tuple(ports)


def _axis(entity, scale):
    if entity.dxftype() != "POLYLINE" or not entity.is_3d_polyline or entity.is_closed:
        raise ValueError("Expected an open DXF 3D centreline")
    return tuple(tuple(v * scale for v in p) for p in entity.points())


def _tagged(doc, layout, source, frame, scale):
    axes = {}
    bodies = {}
    ports = defaultdict(list)
    windows = []
    rings = defaultdict(list)
    outlines = defaultdict(list)
    handles = {}
    owners = {}
    ignored = 0
    for entity in layout:
        if not entity.has_xdata(APP):
            if entity.dxf.layer.upper() == glazing.LAYER:
                raise ValueError("Missing DXF glazing identity")
            ignored += 1
            continue
        data = read_tags(entity)
        kind = data.pop("kind")
        uid = data.pop("uid")
        if kind in ("element", "space", "architecture", "glazing") and data.pop("frame") != frame:
            raise ValueError("DXF frame differs from selection")
        if kind == "element" and uid not in owners:
            owners[uid] = (entity, data)
        elif kind == "port":
            ports[uid].append((entity, data))
            handles[entity.dxf.handle] = (uid, data["id"])
        elif kind == "axis" and uid not in axes and not data:
            axes[uid] = entity
        elif kind == "envelope" and uid not in bodies and not data:
            bodies[uid] = entity
        elif kind == "glazing" and set(data) == {"room"}:
            windows.append((entity, uid, data["room"]))
        elif kind == "architecture":
            outlines[uid].append((entity, data))
        elif kind == "space":
            rings[uid].append((entity, data))
        else:
            raise ValueError("Duplicate or unexpected DXF model record")
    if (axes.keys() | ports.keys() | bodies.keys()) - owners.keys():
        raise ValueError("Orphan DXF ports or axes")
    native = {}
    spaces = tuple(room(uid, rows, scale, native) for uid, rows in rings.items())
    panes = glazing.tagged(doc, windows, scale, spaces, native)
    declared = [v for k, v in doc.header.custom_vars if k == BUILDING]
    count = sum(map(len, outlines.values()))
    if declared != ([f"{len(outlines)} / {count}"] if outlines else []):
        raise ValueError("Missing or unexpected DXF architectural profiles")
    parts = []
    for uid, rows in outlines.items():
        identities = {(d.pop("source_uid"), d.pop("part_kind")) for _, d in rows}
        if len(identities) != 1:
            raise ValueError("DXF architectural profiles disagree on identity")
        source_uid, kind = identities.pop()
        profile = room(uid, rows, scale, native)
        parts.append(ArchitecturalPart.from_profile(profile, kind=kind, source_uid=source_uid))
    elements = []
    for uid, (item, data) in owners.items():
        info = dict(handle=item.dxf.handle, ports={}, axis=axes[uid].dxf.handle if uid in axes else None)
        native[uid] = info
        box = envelopes.extract(data)
        if (box is not None) != (uid in bodies):
            raise ValueError("Unexpected or missing DXF coordination envelope")
        element = Element(
            box=box,
            uid=uid,
            origin_m=_position(item, data, scale),
            axis_m=_axis(axes[uid], scale) if uid in axes else (),
            ports=_ports(ports[uid], handles, scale, info),
            **data,
        )
        if box:
            coords, height = ring(bodies[uid], scale)
            corners = envelopes.corners(element)
            if (
                len(coords) != 4
                or not height
                or abs(height - box.size_m[2]) > 1e-8
                or any(dist(a, b) > 1e-8 for a, b in zip(coords, corners[:4], strict=True))
            ):
                raise ValueError("Changed DXF coordination envelope: " + uid)
            info["envelope"] = bodies[uid].dxf.handle
        elements.append(element)
    return Observation(
        Model(frame=frame, elements=tuple(elements), spaces=spaces, architecture=tuple(parts), glazing=panes),
        dict(
            source_sha256=file_hash(source),
            length_scale_m=scale,
            version=doc.dxfversion,
            ignored_entities=ignored,
            **({"measured_glazing_faces": len(panes)} if panes else {}),
        ),
        native,
        (
            *(
                (
                    "Each glass face records a net rectangle. Verify operability, frame size and construction separately.",
                )
                if panes
                else ()
            ),
            "Native DXF model-space points, axes and closed room rings with BSA XDATA. Unrelated entities and drawing annotations are ignored. No DWG or plot acceptance.",
        ),
    )


def read(source, *, frame, host):
    ezdxf = engine()
    try:
        doc = ezdxf.readfile(source)
        audit = doc.audit()
    except ezdxf.DXFError as error:
        raise ValueError("Cannot read the selected DXF") from error
    if audit.errors or audit.fixes:
        raise ValueError("Repair DXF audit findings in a separate source copy first")
    if doc.units not in (ezdxf.units.M, ezdxf.units.MM):
        raise ValueError("Set DXF INSUNITS to metres or millimetres")
    scale = 1.0 if doc.units == ezdxf.units.M else 0.001
    layout = doc.modelspace()
    if APP not in doc.appids:
        if any(e.has_xdata(APP) or e.dxf.layer.upper() == "A-VOID" for e in layout):
            raise ValueError("Room voids or model data require the DXF exchange profile")
        return external(source, layout, frame, scale)
    return _tagged(doc, layout, source, frame, scale)
