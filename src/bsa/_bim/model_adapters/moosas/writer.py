"""Emit a real MOOSAS XML and GEO per room, plus a relocatable manifest."""

from ...readback.codec import dump_json
from .rooms import PROFILE, hashes, source_room


def write(model, target, *, host):
    from ...storey_rooms import recognise

    if not model.spaces:
        raise ValueError("MOOSAS room conversion requires at least one bounded space")
    spaces = sorted(model.spaces, key=lambda s: s.uid)
    rooms = [source_room(i, space) for i, space in enumerate(spaces, 1)]
    results = recognise(rooms, target.parent / "rooms", portable=True)
    entries = []
    for s, row in zip(spaces, results, strict=True):
        ids = hashes(target.parent, row["id"], row["interior_rings"])
        entries.append(
            dict(
                id=row["id"],
                uid=s.uid,
                number=s.number,
                name=s.name,
                holes=row["interior_rings"],
                source_area_m2=s.area_m2,
                files=ids,
            )
        )
    dump_json(target, dict(schema=PROFILE, frame=model.frame, rooms=entries))
