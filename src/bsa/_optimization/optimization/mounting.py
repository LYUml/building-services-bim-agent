"""Screen the indoor-unit lower face on a fixed room-air mounting axis."""

import csv
from pathlib import Path

from .. import workspace
from ..readback.codec import load_json
from ..source_refs import file_hash


def _match(rooms, plan, path, products):
    with path.open("r", newline="", encoding="utf8") as fp:
        schedule = list(csv.DictReader(fp))
    for room, row, zone in zip(rooms, plan, schedule, strict=True):
        if row["indoor"] not in products:
            raise ValueError("No supported mounting-height evidence for " + row["indoor"])
        if (room["key"] != row["key"] or room["id"] != row["room"] or zone["zone"] != room["key"]
                or zone["room_id"] != room["id"] or zone["indoor"] != row["indoor"]
                or zone["outdoor"] != row["outdoor"] or float(zone["height_m"]) != room["h"]):
            raise ValueError("Indoor unit, room or survey height differs from the zone schedule")


def screen(root, saved, model):
    """Rebuild the axis on each plan and reject impossible layouts. Never grant approval."""
    if saved["evaluator"] != "roomair":
        raise ValueError("The indoor height screen requires a roomair study")
    from ..roomair import circuits
    from ..roomair.optimization import planning
    from ..split_system import indoor_height

    model = Path(model).resolve()
    origin = saved["inputs"]["model"]
    if not workspace.allowed(model) or not model.is_file() or file_hash(model) != origin:
        raise ValueError("Supply the original dwelling survey for the indoor height screen")
    data = load_json(model)
    first = load_json(root / saved["baseline_id"] / "source.json")
    config = first["configuration"]
    brief = config["brief"]
    rooms, scope = planning.measure(data, brief)
    if not rooms:
        raise ValueError("Missing surveyed rooms for indoor height")
    issued, products, exclusions = None, {r["key"]: set() for r in rooms}, {}
    for row in saved["candidates"]:
        folder = root / row["id"]
        source, plan = load_json(folder / "source.json"), load_json(folder / "plan.json")
        if (source["schema"] != "bsa.roomair-inputs/1" or source["inputs"]["model"] != origin
                or source["configuration"] != config or source["choices"] != row["choices"]
                or plan["schema"] != "bsa.roomair-plan/1" or plan["scope"] != scope):
            raise ValueError("Survey, room-air scope or choices changed during height screening")
        options = plan["rooms"]
        _match(rooms, options, folder / "zones.csv", indoor_height.PRODUCTS)
        nodes, _ = circuits.layout(rooms, options, brief)
        limits = indoor_height.study(data, brief, rooms, options, system={"nodes": nodes})
        reasons = []
        for zone, circuit in limits["circuits"].items():
            products[zone].add(circuit.pop("indoor"))
            if circuit["status"] == "fail":
                reasons.append(f"{zone} indoor unit height margin {circuit['margin_mm']:g} mm")
        # All supported FDXM bodies have the same height and use the same room datum.
        # If later layouts introduce a variable axis they must retain separate bounds.
        if issued is None:
            issued = limits
        elif issued != limits:
            raise ValueError("The fixed-axis height screen requires common mounting geometry")
        if reasons:
            exclusions[row["id"]] = reasons
    if file_hash(model) != origin:
        raise ValueError("Survey changed during indoor height check")
    for zone, circuit in issued["circuits"].items():
        circuit["products"] = sorted(products[zone])
    issued.update(
        model_sha256=origin, evaluated_count=len(saved["candidates"]), excluded_count=len(exclusions),
        original_feasible_count=saved["feasible_count"],
        remaining_count=sum(row["feasible"] and row["id"] not in exclusions for row in saved["candidates"]),
        basis=indoor_height.BOUND, field_verified=False, construction_approved=False,
    )
    return issued, exclusions
