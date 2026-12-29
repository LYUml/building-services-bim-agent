"""Write editable model-space points, curves and solid envelopes in metres."""

from uuid import uuid4

from ...readback import envelopes
from ...readback.primitives import body_spec, ensure_writable
from . import glazing, rooms
from .attributes import BUILDING, DOCUMENT, ELEMENT, FRAME, PORT, PROFILE, engine, tag
from .geometry import curve, envelope, validate_solid


def _layers(r, doc, *, glass):
    layers = {}
    for name, color in (
        ("A-ROOM", (155, 165, 181)),
        (glazing.LAYER, (54, 139, 191)),
        ("A-BUILDING", (184, 182, 173)),
        ("A-REFERENCE", (162, 180, 197)),
        ("BSA-OBJECT", (10, 60, 80)),
        ("M-AXIS", (41, 80, 120)),
        ("M-PORT", (226, 130, 22)),
        ("M-ENVELOPE", (34, 139, 179)),
        ("BSA-UNPLACED", (120, 120, 120)),
    ):
        if name == glazing.LAYER and not glass:
            continue
        layer = r.Layer()
        layer.Name = name
        layer.Visible = name not in ("BSA-UNPLACED", "A-REFERENCE")
        layer.Color = (*color, 255)
        layers[name] = doc.Layers.Add(layer)
    return layers


def write(model, target, *, host):
    index = ensure_writable(model)
    if target.exists():
        raise ValueError("Use a fresh 3DM output")
    r = engine()
    doc = r.File3dm()
    doc.ApplicationName = "Building Services Agent"
    doc.Settings.ModelUnitSystem = r.UnitSystem.Meters
    doc.Strings[DOCUMENT] = PROFILE
    doc.Strings[FRAME] = model.frame
    if model.architecture:
        doc.Strings[BUILDING] = str(len(model.architecture))
    layers = _layers(r, doc, glass=bool(model.glazing))

    def attrs(layer, name):
        data = r.ObjectAttributes()
        data.LayerIndex = layers[layer]
        data.Name = name
        return data

    ids = {key: uuid4() for key in index.ports}
    for e in model.elements:
        spec = body_spec(e)
        name = e.mark or e.uid
        a = attrs("BSA-OBJECT" if e.origin_m else "BSA-UNPLACED", name)
        tag(
            a,
            "element",
            e,
            ELEMENT,
            uid=e.uid,
            located=e.origin_m is not None,
            axis=bool(e.axis_m),
            body=spec is not None,
            port_count=len(e.ports),
            **envelopes.properties(e.box),
        )
        owner = str(doc.Objects.AddPoint(*(e.origin_m or (0, 0, 0)), a))
        if e.axis_m:
            a = tag(attrs("M-AXIS", name), "axis", e, owner=owner)
            doc.Objects.AddCurve(curve(r, e.axis_m), a)
        if spec:
            solid = envelope(r, spec)
            validate_solid(r, solid)
            a = tag(attrs("M-ENVELOPE", name), "body", e, owner=owner)
            doc.Objects.AddExtrusion(solid, a)
        for p in e.ports:
            key = e.uid, p.id
            peer = index.neighbour.get(key)
            a = attrs("M-PORT" if p.origin_m else "BSA-UNPLACED", name + "/" + p.id)
            a.Id = ids[key]
            tag(
                a,
                "port",
                p,
                PORT,
                owner=owner,
                located=p.origin_m is not None,
                peer=str(ids[peer]) if peer else None,
            )
            if doc.Objects.AddPoint(*(p.origin_m or (0, 0, 0)), a) != ids[key]:
                raise ValueError("Could not retain 3DM port identifier")
    for p in model.architecture:
        layer = "A-REFERENCE" if p.is_reference else "A-BUILDING"
        rooms.write(r, doc, attrs(layer, p.uid), p.profile(), p)
    owners = {}
    for s in model.spaces:
        owners[s.uid] = str(rooms.write(r, doc, attrs("A-ROOM", s.number or s.uid), s))
    glazing.write(r, doc, model, owners, attrs)
    if not doc.Write(str(target), 8):
        raise ValueError("Could not write 3DM version 8")
