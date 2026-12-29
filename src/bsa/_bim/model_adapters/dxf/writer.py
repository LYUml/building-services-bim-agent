"""Preserve model coordinates in millimetres. Do not position entities from labels."""

from ...readback import envelopes
from ...readback.primitives import ensure_writable
from . import glazing
from .tags import APP, BUILDING, attach, engine, fields

LAYERS = {
    "A-ROOM": (8, 25),
    "A-VOID": (8, 13),
    "A-BUILDING": (8, 18),
    "A-REFERENCE": (9, 13),
    "M-DUCT-AXIS": (5, 35),
    "M-FLEX-AXIS": (4, 25),
    "P-PIPE-AXIS": (3, 35),
    "M-OBJECT": (2, 25),
    "M-ENVELOPE": (4, 35),
    "M-PORT": (30, 18),
    "BSA-UNPLACED": (8, 0),
}


def _mm(position):
    return tuple(v * 1000 for v in position)


def _marker(layout, position, layer):
    # The hidden origin is a record holder only for objects without observed placement.
    return layout.add_point(
        _mm(position or (0, 0, 0)), dxfattribs={"layer": layer if position else "BSA-UNPLACED"}
    )


def _room(layout, space, frame, part=None):
    if not space.loops_m:
        raise ValueError("DXF room export needs an observed boundary: " + space.uid)
    z = space.loops_m[0][0][2]
    first = None
    for i, loop in enumerate(space.loops_m):
        if any(abs(p[2] - z) > 1e-9 for p in loop):
            raise ValueError("DXF room rings must share a horizontal plane")
        profile = layout.add_lwpolyline(
            [_mm(p)[:2] for p in loop],
            format="xy",
            close=True,
            dxfattribs={
                "layer": ("A-REFERENCE" if part.is_reference else "A-BUILDING")
                if part
                else ("A-VOID" if i else "A-ROOM"),
                "elevation": z * 1000,
                "thickness": (space.height_m or 0) * 1000,
            },
        )
        if i == 0:
            first = profile.dxf.handle
        if part:
            attach(
                profile,
                "architecture",
                frame=frame,
                ring=i,
                uid=part.uid,
                part_kind=part.kind,
                source_uid=part.source_uid,
            )
        else:
            attach(profile, "space", frame=frame, ring=i, **fields(space, "uid", "number", "name", "area_m2"))
    return first


def write(model, target, *, host):
    ensure_writable(model)
    if target.exists():
        raise ValueError("Use a new DXF model path")
    ezdxf = engine()
    doc = ezdxf.new("R2018", setup=True)
    doc.units = ezdxf.units.MM
    doc.header["$PDMODE"] = 35
    doc.header["$PDSIZE"] = 65.0
    doc.appids.new(APP)
    if model.architecture:
        count = sum(len(p.loops_m) for p in model.architecture)
        doc.header.custom_vars.append(BUILDING, f"{len(model.architecture)} / {count}")

    for name, (colour, weight) in LAYERS.items():
        doc.layers.new(name, dxfattribs=dict(color=colour, lineweight=weight))
    doc.layers.get("BSA-UNPLACED").off()
    doc.layers.get("A-REFERENCE").off()
    layout = doc.modelspace()
    ports = {}
    for part in model.architecture:
        _room(layout, part.profile(), model.frame, part)
    owners = {s.uid: _room(layout, s, model.frame) for s in model.spaces}
    glazing.write(doc, layout, model, owners)
    for e in model.elements:
        obj = _marker(layout, e.origin_m, "M-OBJECT")
        attach(
            obj,
            "element",
            frame=model.frame,
            located=e.origin_m is not None,
            **fields(e, "uid", "role", "mark", "fitting", "length_m", "flow_l_s"),
            **envelopes.properties(e.box),
        )
        if e.box:
            corners = envelopes.corners(e)
            outline = layout.add_lwpolyline(
                [_mm(p)[:2] for p in corners[:4]],
                format="xy",
                close=True,
                dxfattribs=dict(
                    layer="M-ENVELOPE", elevation=corners[0][2] * 1000, thickness=e.box.size_m[2] * 1000
                ),
            )
            attach(outline, "envelope", uid=e.uid)
        if e.axis_m:
            layer = {"pipe": "P-PIPE-AXIS", "flex_duct": "M-FLEX-AXIS"}.get(e.role, "M-DUCT-AXIS")
            line = layout.add_polyline3d([_mm(p) for p in e.axis_m], dxfattribs={"layer": layer})
            attach(line, "axis", uid=e.uid)
        for p in e.ports:
            ports[e.uid, p.id] = _marker(layout, p.origin_m, "M-PORT")
    for e in model.elements:
        for p in e.ports:
            attach(
                ports[e.uid, p.id],
                "port",
                uid=e.uid,
                located=p.origin_m is not None,
                first_m=p.size_m[0] if p.size_m else None,
                second_m=p.size_m[1] if len(p.size_m) == 2 else None,
                peer=ports[p.peers[0]].dxf.handle if p.peers else None,
                **fields(
                    p,
                    "id",
                    "normal",
                    "width_axis",
                    "shape",
                    "service",
                    "system",
                    "direction",
                    "flow_l_s",
                    "assigned_l_s",
                    "connected",
                ),
            )
    from ezdxf import zoom

    zoom.extents(layout, factor=1.1)
    doc.saveas(target)
