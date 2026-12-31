"""Recheck that a temperature change leaves each installed unit admissible."""

from bsa.split_system import service_zones
from bsa.unit_selection import capacity
from . import thermal_loads


def prediction(rooms, rows, b):
    parallel = "parallel_service" in b.get("split", {})
    sources = service_zones.mapping(rooms, b, rows) if parallel else rooms
    aligned = []
    for source, row in zip(sources, rows, strict=True):
        if parallel:
            room = source["parent"]
            scene = {}
            service_zones.bind(scene, source["zone"], source, b)
            duty = scene["circuit_duty"]
        else:
            room = source
            if room["key"] != row["key"] or room["id"] != row["room"]:
                raise ValueError("Control room order")
            duty = thermal_loads.duty(room, b)
        try:
            product = capacity.choose(duty, b, room)
        except ValueError:
            return [], row["key"] + " insufficient capacity"
        if product[:2] != [row["indoor"], row["outdoor"]]:
            return [], row["key"] + " equipment change required"
        if parallel and source["index"] == 0 and "room_program" in b:
            duty["program"] = thermal_loads.duty(room, b)["program"]
        aligned.append(dict(row, **duty, balanced_pa=row["services"]["air"]["fan_pa"]))
    return aligned, None
