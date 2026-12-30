"""Reconnect measured terminal duties to their respective air streams."""

from dataclasses import replace

from bsa.readback.air_envelopes import TOL, body
from bsa.readback.air_networks import trees
from bsa.readback.clearance import Scene
from bsa.readback.model import number

from bsa.roomair.projection.joints import branch


def recirculation(model, index, rooms, evidence):
    """Check each measured five-member room circuit, including the return path."""
    records = evidence["circuits"]
    fixed = {}
    by_zone = {}
    for row in records:
        zone = row["zone"]
        room = rooms[row["room"]]
        unit = index.elements[row["supply"]["source"]]
        supply = index.elements[row["supply"]["end"]]
        ret = index.elements[row["return_air"]["source"]]
        required = dict(key=zone, q_lps=unit.flow_l_s, diameter_mm=row["supply"]["diameter_mm"])
        members = [unit.uid, supply.uid, ret.uid, row["supply"]["mark"], row["return_air"]["mark"]]
        if (
            zone in by_zone
            or room.number != zone
            or members != row["members"]
            or any(k in fixed for k in members)
            or unit.box is None
            or unit.box.kind != "split_indoor"
            or unit.box.reference != row["indoor"]
            or unit.origin_m[2] != row["centre_z_m"]
            or not supply.box
            or not ret.box
            or supply.box.kind != "terminal"
            or ret.box.kind != "terminal"
            or row["outlets_xy_m"] != [*supply.origin_m[:2], *ret.origin_m[:2]]
            or branch(index, required, supply=True) != row["supply"]
            or branch(index, required, supply=False) != row["return_air"]
        ):
            raise ValueError("Room-air circuit differs from measured connections at " + zone)
        fixed.update({key: body(index.elements[key]) for key in members})
        by_zone[zone] = row
    if not fixed:
        raise ValueError("No room circuits to coordinate")
    scene = Scene(replace(model, elements=tuple(e for e in model.elements if e.uid in fixed)), tolerance=TOL)
    for row in records:
        result = scene.check(rooms[row["room"]], row["members"], free_m=evidence["minimum_clear_m"])
        if any(failure not in row["failures"] for failure in result.pop("failures")):
            raise ValueError("Missing room clearance failure at " + row["zone"])
        if result != row["clearance"]:
            raise ValueError("Measured room-air mounting differs at " + row["zone"])
    return by_zone, fixed


def supply(model, index, profiles, rooms, records, fixed, outer):
    network = replace(model, elements=tuple(e for e in model.elements if e.uid not in fixed))
    groups = trees(network)
    sources = records["source_rooms"]
    deliveries = {x["terminal"]: x for x in records["deliveries"]}
    if (
        not sources
        or set(sources) != set(groups)
        or len(deliveries) != len(records["deliveries"])
        or len({d["room"] for d in deliveries.values()}) != len(deliveries)
        or set(deliveries) != {e.uid for e in network.elements if e.role == "terminal"}
    ):
        raise ValueError("Duplicate or missing supply assignments")
    moving = {}
    z = None
    for key, members in groups.items():
        start = index.elements[key]
        if not start.box or len(start.ports) != 1 or start.box.kind != "equipment":
            raise ValueError("Missing measured supply connection box " + key)
        if z is None:
            z = start.origin_m[2]
        for uid in sorted(members):
            item = index.elements[uid]
            if item.role not in {"equipment", "terminal", "duct", "fitting"} or (
                item.role == "equipment" and uid != key
            ):
                raise ValueError("Unexpected equipment on supply tree " + key)
            if getattr(item, "outer_diameter_m", None) and item.outer_diameter_m > outer + TOL:
                raise ValueError("Physical duct larger than the reserved envelope")
            measured = body(item, outer=outer, axis=start.box.x_axis)
            if abs((measured.bottom + measured.top) / 2 - z) > TOL:
                raise ValueError("Supply must stay on a single layer")
            moving[uid] = measured
            if item.role in ("equipment", "terminal"):
                room_id = sources[key] if uid == key else deliveries[uid]["room"]
                room = rooms[room_id]
                if (
                    not item.box
                    or item.box.kind != item.role
                    or len(item.ports) != 1
                    or not profiles[room_id].buffer(TOL).covers(measured.footprint)
                ):
                    raise ValueError("Connection outside the designated room " + uid)
                if uid != key:
                    entry = deliveries[uid]
                    if (
                        entry["zone"] != room.number
                        or key != entry["source"]
                        or abs(number(entry["flow_l_s"], positive=True) - item.flow_l_s) > TOL
                    ):
                        raise ValueError("Terminal duty or assignment differs at " + uid)
    return groups, moving, sources, deliveries
