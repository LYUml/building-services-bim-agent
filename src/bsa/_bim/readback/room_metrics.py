"""Plan areas, uniform-height prism volumes and point locations in model coordinates."""

from .footprints import polygon
from .locations import locate_terminals


def measure(model, *, z_tolerance_m=1e-4, boundary_m=0.001):
    """Return the source area and net polygon area separately. Preserve unknown heights."""
    footprints = {}
    rooms = {}
    for space in sorted(model.spaces, key=lambda s: s.uid):
        row = dict(
            floor_m=None,
            height_m=space.height_m,
            footprint_m2=None,
            volume_m3=None,
            interior_m=None,
            points=None,
        )
        rooms[space.uid] = row
        if not space.loops_m:
            continue
        shape, _ = polygon(space, z_tolerance_m=z_tolerance_m)
        floor = space.loops_m[0][0][2]
        row.update(
            interior_m=(*shape.representative_point().coords[0], floor),
            floor_m=floor,
            footprint_m2=shape.area,
        )
        if space.height_m is not None:
            row.update(volume_m3=shape.area * space.height_m)
            footprints[space.uid] = shape, floor, space.height_m

    # A partial set cannot exclude a second candidate or establish a zero count.
    if not footprints or len(footprints) != len(rooms):
        return rooms, []
    records = locate_terminals(model, footprints, boundary_m=boundary_m)["records"]
    for row in rooms.values():
        row["points"] = 0
    for item in records:
        if item["status"] == "located":
            rooms[item["space"]]["points"] += 1
    return rooms, records
