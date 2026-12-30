"""Resolve every eligible room, size equipment and retain independent plan checks."""

from collections import Counter
from math import fsum

from bsa.field import spaces
from bsa.readback.model import identifier

from bsa.unit_selection import capacity
from .. import selection, survey, thermal_loads


def measure(model, brief):
    if not isinstance(model, dict) or set(model) != {
        "site",
        "building",
        "source",
        "credit",
        "units",
        "elements",
    }:
        raise ValueError("Expected a complete normalized residential survey")
    for name in ("site", "building", "source", "credit"):
        identifier(model[name], name)
    if model["units"] != "metres, +X east +Y north +Z up":
        raise ValueError("Metric east/north/up survey required")
    if not isinstance(model["elements"], list) or not model["elements"]:
        raise ValueError("Survey elements required")
    for elem in model["elements"]:
        for field in ("id", "floor", "kind", "category"):
            identifier(elem[field], field)
    levels = survey.prepare(model, brief)
    rooms = survey.flatten(levels)
    if "_intake" in brief:
        from .. import intake

        intake.validate(brief["_intake"], rooms)
    areas = [e for e in model["elements"] if e["category"] == "area"]
    served = {r["id"] for r in rooms}
    scope = dict(
        site=model["site"],
        building=model["building"],
        source=model["source"],
        credit=model["credit"],
        floors=len(levels),
        source_elements=len(model["elements"]),
        source_areas=len(areas),
        served_rooms=len(rooms),
        served_by_kind=dict(Counter(r["kind"] for r in rooms)),
        omitted_by_kind=dict(Counter(e["kind"] for e in areas if e["id"] not in served)),
        source_net_m2=fsum(r["net_area_m2"] for r in rooms),
        thermal_polygon_m2=fsum(r["sim_area_m2"] for r in rooms),
        openings=sum(len(r["windows"]) for r in rooms),
    )
    return rooms, scope


def _room(room, brief, obstacles, rank):
    duty = thermal_loads.duty(room, brief)
    choices = brief["devices"]
    skipped = []
    # Start from the smallest device that meets all four duties at this setpoint.
    for _ in range(rank):
        smaller = capacity.choose(duty, dict(brief, devices=choices), room)
        skipped.append(smaller[0])
        choices = [d for d in choices if d[2] > smaller[2]]
    chosen = dict(brief, devices=choices)
    row = selection.solve(room, chosen, obstacles)
    device = next(d for d in choices if d[0] == row["indoor"])
    required = capacity.targets(duty, brief["loads"]["margin"])
    available = capacity.available(device)
    return dict(
        **row,
        skipped_eligible=skipped,
        required_w=required,
        rated_w=available,
        capacity_pass=all(available[k] >= required[k] for k in required),
    )


def plan(model, brief, rank):
    rooms, scope = measure(model, brief)
    obstacles = spaces.parse(model)
    rows = []
    for room in rooms:
        try:
            rows.append(_room(room, brief, obstacles[room["floor"]], rank))
        except ValueError as error:
            raise ValueError(
                f"{room['key']} cannot be simulated with equipment rank {rank}: {error}"
            ) from error
    return rooms, dict(schema="bsa.roomair-plan/1", scope=scope, rooms=rows, construction_approved=False)
