"""Resolve the room chord, adjacent building cuts and measured longitudinal stations."""

from math import atan2, degrees

from bsa.readback.section_plane import Plane
from bsa.readback.sections import dot


def section(model, room, polygon, unit, supply, ret, branches):
    plane = Plane.through(unit.origin_m, supply.origin_m)
    z = unit.origin_m[2]
    base = room.loops_m[0][0][2]

    def station(p):
        along, offset = plane.project(p)
        if abs(offset) > 2e-5 or abs(p[2] - z) > 2e-5:
            raise ValueError("A single level section cannot cover the whole branch")
        return along

    def device(e):
        if dot(plane.direction, e.box.x_axis[:2]) < 0.999999:
            raise ValueError("Device local axis differs from section")
        x = station(e.origin_m)
        half = e.box.size_m[0] / 2
        dz = e.box.size_m[2] / 2
        return dict(
            uid=e.uid,
            centre_m=x,
            x_m=[x - half, x + half],
            z_m=[z - dz, z + dz],
            width_m=e.box.size_m[1],
            reference=e.box.reference,
        )

    items = {k: device(e) for k, e in (("intake", ret), ("unit", unit), ("outlet", supply))}
    for key in ("supply", "return_air"):
        b = branches[key]
        x0, x1 = map(station, b["axis_m"])
        r = b["diameter_mm"] / 2000
        if x1 <= x0:
            raise ValueError("Reversed duct station")
        items[key] = dict(uid=b["mark"], x_m=[x0, x1], z_m=[z - r, z + r])
    sequence = [items[k] for k in ("intake", "return_air", "unit", "supply", "outlet")]
    if any(abs(a["x_m"][1] - b["x_m"][0]) > 2e-5 for a, b in zip(sequence, sequence[1:])):
        raise ValueError("Inconsistent measured joint stations")
    left, right = plane.containing(polygon, items["intake"]["centre_m"], items["outlet"]["centre_m"])
    upper = base + room.height_m
    record = dict(
        origin_m=list(plane.origin),
        axis_xy=list(plane.direction),
        azimuth_deg=degrees(atan2(*plane.direction)) % 360,
        floor_m=base,
        ceiling_m=upper,
        axis_z_m=z,
        room_x_m=[left, right],
        chord_m=right - left,
        terminal_centres_m=items["outlet"]["centre_m"] - items["intake"]["centre_m"],
        items=items,
        context=plane.section(model.architecture, left=left - 0.40, right=right + 0.40, base=base, top=upper),
    )
    return plane, record
