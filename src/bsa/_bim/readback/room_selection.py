"""Explicit, coordinate-preserving room geometry projection for any observed model."""

from math import fsum

from .model import Model, identifier


def validate(rooms):
    if not isinstance(rooms, (list, tuple)) or not rooms:
        raise ValueError("Select one or more room UIDs")
    ids = {identifier(k, "room UID") for k in rooms}
    if len(ids) != len(rooms):
        raise ValueError("Use each room UID once")
    return ids


def project(model, rooms):
    ids = validate(rooms)
    spaces = tuple(s for s in model.spaces if s.uid in ids)
    missing = ids - {s.uid for s in spaces}
    if missing:
        raise ValueError("Unknown room UIDs: " + ", ".join(sorted(missing)))
    glazing = tuple(g for g in model.glazing if g.space_uid in ids)
    selected = Model(frame=model.frame, spaces=spaces, glazing=glazing, elements=())
    omitted = dict(
        spaces=[s.uid for s in model.spaces if s.uid not in ids],
        glazing=[g.uid for g in model.glazing if g.space_uid not in ids],
        architecture=[a.uid for a in model.architecture],
        elements=[e.uid for e in model.elements],
        ports=[(e.uid, p.id) for e in model.elements for p in e.ports],
    )
    description = dict(
        schema="bsa.room-selection/1",
        frame=model.frame,
        room_uids=[s.uid for s in spaces],
        glazing_hosts={g.uid: g.space_uid for g in glazing},
        net_glass_m2=fsum(g.area_m2 for g in glazing),
        omitted=omitted,
        omissions={k: len(v) for k, v in omitted.items()},
        missing_boundaries=[s.uid for s in spaces if not s.loops_m],
        missing_heights=[s.uid for s in spaces if s.height_m is None],
        limitations=[
            "Selected room geometry and observed net glass only, in the original frame.",
            "Excluded neighbours do not establish exterior exposure or shading. No boundary conditions inferred.",
            "Service networks, architecture objects and supply checks remain with the source.",
        ],
    )
    return selected, description
