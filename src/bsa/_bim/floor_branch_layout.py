"""Match scheduled rooms and fit two-outlet VAV branches to verified rectangular bays."""
import math


def scheduled_rooms(architecture, duties):
    for number, flows in duties.items():
        if len(flows) != 2 or any(type(q) not in (float, int) or not math.isfinite(q) or q <= 0 for q in flows):
            raise ValueError("Each room needs two positive terminal duties in L/s")
        matches = [r for r in architecture["rooms"] if r["number"] == number]
        if len(matches) != 1 or not str(number).isalnum():
            raise ValueError("Expected one identifiable native room per room schedule entry")
        yield matches[0], flows


def layout(source, room, recognised, flows, family, proposal):
    from shapely.geometry import Point, Polygon

    number = room["number"]
    polygon = Polygon([(x * 1000, y * 1000) for x, y in recognised["boundary_vertices"]])
    if polygon.symmetric_difference(polygon.envelope).area > 1000:
        raise ValueError("This layout requires an axis-aligned rectangular room")
    x0, y0, x1, y1 = polygon.bounds
    if x1 - x0 < 4600 or y1 - y0 < 3000:
        raise ValueError("Insufficient space for the reviewed two-outlet layout")
    ceilings = [c for c in source["architecture"]["ceilings"] if len(c["loops_mm"]) == 1 and
                Polygon([p[:2] for p in c["loops_mm"][0]]).covers(polygon.buffer(-1))]
    if len(ceilings) != 1:
        raise ValueError("Expected one level linked ceiling covering the room")
    levels = [p[2] for p in ceilings[0]["loops_mm"][0]]
    if max(levels) - min(levels) > 0.5:
        raise ValueError("Expected one level linked ceiling covering the room")
    for device in source["elements"]:
        if (device["category"] in ("OST_DuctTerminal", "OST_MechanicalEquipment")
                and device.get("xyz_mm") and polygon.covers(Point(device["xyz_mm"][:2]))):
            raise ValueError("Selected room already has a terminal or a mechanical device")
    z = levels[0]
    ymid = (y0 + y1) / 2
    terms = [dict(tag=f"SA-{number}-{i+1}", xy_mm=[x0 + (x1-x0)*f, ymid + s*(y1-y0)*0.26], flow_l_s=q)
             for i, (f, s, q) in enumerate(zip((0.42, 0.76), (1, -1), flows))]
    vav = [x0 + 800, ymid, z + family["plenum_centre_above_ceiling_mm"]]
    if proposal is not None:
        equipment, *points = proposal
        if abs(equipment[2] - vav[2]) > 0.5 or any(abs(p[2] - z) > 0.5 for p in points):
            raise ValueError("Placement elevations must agree with the ceiling and reviewed VAV datum")
        if not all(polygon.contains(Point(p[:2])) for p in proposal):
            raise ValueError("Proposed device lies outside its assigned native room")
        vav = equipment
        for terminal, p in zip(terms, points):
            terminal["xy_mm"] = p[:2]
    row = dict(tag="VAV-" + number, room_uid=room["uid"], room_number=number, area_m2=recognised["floor_area_m2"],
               ceiling_id=ceilings[0]["id"], ceiling_z_mm=z, vav_mm=vav, main_end_x_mm=x1-450, terminals=terms)
    return row, polygon.bounds
