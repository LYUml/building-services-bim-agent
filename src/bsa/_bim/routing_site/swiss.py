"""Reuse BSA's Swiss Dwellings inventory without simplifying surveyed boundaries."""

from bsa.readback.codec import load_json
from bsa.readback.model import identifier

from bsa.field import spaces

from .brief import fields
from .geometry import Part


def read(path, settings):
    fields(settings, "adapter sha256 floor unit")
    level, unit = (identifier(settings[k], k) for k in ("floor", "unit"))
    data = load_json(path)
    if data["units"] != "metres, +X east +Y north +Z up":
        raise ValueError("Swiss building requires the declared metre survey frame")
    for key in ("site", "building", "source", "credit"):
        identifier(data[key], key)
    rows = spaces.parse(data).get(level, [])
    home = spaces.homes(rows).get(unit, [])
    if not home:
        raise ValueError("No residential unit on the requested storey")
    selected = {e["id"] for e in home}
    rooms = []
    obstacles = []
    for row in rows:
        if row["category"] not in ("area", "separator", "feature", "opening"):
            raise ValueError("Unknown survey category " + row["id"])
        item = Part(row["id"], row["kind"], row["p"], row["z"], row["h"])
        if item.id in selected:
            rooms.append(item)
        else:
            obstacles.append(item)
    context = dict(
        source=data["source"],
        credit=data["credit"],
        site=data["site"],
        building=data["building"],
        frame="swiss-" + data["building"] + "-" + level,
        storey_objects=len(rows),
        building_objects=len(data["elements"]),
        height_basis="Source elevations and heights can include defaults. Clear ceiling, structure and plenum depth are unverified.",
    )
    return rooms, obstacles, context
