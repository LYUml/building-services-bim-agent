"""Author real room shells, native section wires and straight run meshes."""

from ...readback.envelopes import category
from ...readback.primitives import ensure_writable
from ...readback.sections import delta
from ...readback.sweep_mesh import envelope
from . import entities as ent
from . import glazing, mesh, ports, rooms, scene
from .coordinates import local_axis


def _room(api, view, root, space, part=None):
    base = space.loops_m[0][0] if space.loops_m else ent.ZERO
    points, faces, order = rooms.construct(space)
    obj = ent.group(api, root, space.number or space.name or space.uid, base)
    view.style(obj, ("reference" if part.is_reference else "building") if part else "space")
    mesh.fill(api, ent.items(api, obj), local_axis(points, base), faces=faces)
    ent.tag(
        api,
        obj,
        dict(
            kind="architecture" if part else "space",
            **(dict(part_kind=part.kind, source_uid=part.source_uid) if part else {}),
            uid=space.uid,
            number=space.number,
            name=space.name,
            area_m2=space.area_m2,
            order=order,
            solid=bool(space.height_m),
        ),
    )
    return obj


def _element(api, view, root, e, connectors):
    base = e.origin_m or (
        e.axis_m[0] if e.axis_m else next((p.origin_m for p in e.ports if p.origin_m), ent.ZERO)
    )
    group = ent.group(api, root, e.mark or e.uid, base)
    view.style(group, "element")
    body = ent.items(api, group)
    members = []
    if e.axis_m:
        axis = ent.group(api, body, "Centreline", delta(e.axis_m[0], base))
        view.style(axis, "axis")
        mesh.path(api, ent.items(api, axis), local_axis(e.axis_m, e.axis_m[0]))
        ent.tag(api, axis, dict(kind="axis"))
        members.append(ent.persistent(api, axis))
    sweep = envelope(e, base)
    if sweep:
        points, faces = sweep
        obj = ent.group(api, body, "Coordination envelope" if e.box else "Straight run")
        view.style(obj, category(e))
        mesh.fill(api, ent.items(api, obj), points, faces=[(face,) for face in faces])
        ent.tag(api, obj, dict(kind="envelope"))
        members.append(ent.persistent(api, obj))
    for p in e.ports:
        connector = ports.create(api, view, body, p, base)
        connectors[e.uid, p.id] = connector
        members.append(ent.persistent(api, connector))
    ent.tag(
        api,
        group,
        dict(
            kind="element",
            uid=e.uid,
            role=e.role,
            mark=e.mark,
            fitting=e.fitting,
            length_m=e.length_m,
            flow_l_s=e.flow_l_s,
            has_origin=bool(e.origin_m),
            members=sorted(members),
            **({"box": e.box.record()} if e.box else {}),
        ),
    )
    return group


def populate(api, document, model, *, hide_spaces=False):
    index = ensure_writable(model)
    view = scene.View(
        api, document, show_rooms=not (model.elements or hide_spaces), show_glazing=bool(model.glazing)
    )
    root = api.ref("ModelGetEntities", document)
    groups = {}
    connectors = {}
    for e in model.elements:
        groups[e.uid] = _element(api, view, root, e, connectors)
    for key, obj in connectors.items():
        peer = index.neighbour.get(key)
        peer_id = ent.persistent(api, connectors[peer]) if peer else None
        ent.tag(api, obj, ports.attributes(index.ports[key], peer_id))
    for part in model.architecture:
        groups[part.uid] = _room(api, view, root, part.profile(), part)
    for space in model.spaces:
        groups[space.uid] = _room(api, view, root, space)
    groups.update(glazing.write(api, view, root, model))
    ent.tag(
        api,
        document,
        dict(
            profile=ent.PROFILE,
            frame=model.frame,
            roots={uid: ent.persistent(api, g) for uid, g in groups.items()},
        ),
        model=True,
    )
    scene.camera(api, document, model)
