"""Screen the indoor-unit lower face on a fixed room-air mounting axis."""

import csv
from math import dist, isclose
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


def _guarded(rooms, options, nodes, ducts, brief, profile):
    """Rebuild both clear runs from their ends, excluding the equipment and terminal allocations."""
    from ..split_system import indoor_height

    actual = indoor_height.study({}, brief, rooms, options, system={"nodes": nodes})
    measured, reasons, shortest = {}, [], []
    for room, row in zip(rooms, options, strict=True):
        key = room["key"]
        record = profile.height(actual["circuits"][key])
        legs = [ducts[prefix + key[1:]] for prefix in ("BS", "BR")]
        lengths = [1000 * dist(leg["start"], leg["end"]) for leg in legs]
        shortest.append(min(lengths))
        geometry = profile.limits(record, *lengths)
        plan = profile.proposal(room, brief, row, row["required_w"])
        if (plan != row.get("product_screen") or geometry["holds"] != plan["mounting"]["holds"]
                or row["outdoor"] != profile.data.OUTDOOR
                or not isclose(sum(lengths), 1000 * row["duct_m"], rel_tol=0, abs_tol=1e-6)
                or not isclose(plan["pressure"]["spare_pa"], row["spare_pa"], abs_tol=1e-6)):
            raise ValueError("AC026 plan, pressure, guard lengths or product evidence changed")
        measured[key] = record
        reasons.extend(f"{key} {hold}" for hold in plan["holds"])
    issued = dict(
        circuits=measured, status="fail" if any(r["status"] == "fail" for r in measured.values()) else "review",
        source=profile.data.INSTALL, minimum_base_mm=profile.MIN_BASE_MM, body_mm=profile.BODY_MM,
        minimum_void_mm=profile.casing()["minimum_void_mm"], minimum_each_mm=profile.MIN_RUN_MM,
        conditional_through_mm=profile.GUARD_THROUGH_MM, field_verified=False, construction_approved=False,
    )
    return issued, reasons, min(shortest)


def screen(root, saved, model):
    """Rebuild the axis on each plan and reject impossible layouts. Never grant approval."""
    if saved["evaluator"] != "roomair":
        raise ValueError("The indoor height screen requires a roomair study")
    from ..roomair import circuits
    from ..roomair.optimization import planning
    from ..roomair.products import slim
    from ..split_system import indoor_height

    model = Path(model).resolve()
    origin = saved["inputs"]["model"]
    if not workspace.allowed(model) or not model.is_file() or file_hash(model) != origin:
        raise ValueError("Supply the original dwelling survey for the indoor height screen")
    data = load_json(model)
    first = load_json(root / saved["baseline_id"] / "source.json")
    config = first["configuration"]
    brief = config["brief"]
    guarded = slim.referenced(brief)
    if guarded:
        slim.validate(brief)
    allowed = {slim.INDOOR} if guarded else indoor_height.PRODUCTS
    rooms, scope = planning.measure(data, brief)
    if not rooms:
        raise ValueError("Missing surveyed rooms for indoor height")
    issued, products, exclusions, short_runs = None, {r["key"]: set() for r in rooms}, {}, []
    for row in saved["candidates"]:
        folder = root / row["id"]
        source, plan = load_json(folder / "source.json"), load_json(folder / "plan.json")
        if (source["schema"] != "bsa.roomair-inputs/1" or source["inputs"]["model"] != origin
                or source["inputs"] != first["inputs"] or source.get("zone_ids") != first.get("zone_ids")
                or source["configuration"] != config or source["choices"] != row["choices"]
                or plan["schema"] != "bsa.roomair-plan/1" or plan["scope"] != scope):
            raise ValueError("Survey, room-air scope or choices changed during height screening")
        options = plan["rooms"]
        _match(rooms, options, folder / "zones.csv", allowed)
        nodes, ducts = circuits.layout(rooms, options, brief)
        if guarded:
            limits, reasons, shortest = _guarded(rooms, options, nodes, ducts, brief, slim)
            short_runs.append(shortest)
        else:
            limits = indoor_height.study(data, brief, rooms, options, system={"nodes": nodes})
            reasons = []
        for zone, circuit in limits["circuits"].items():
            products[zone].add(circuit.pop("indoor"))
            if circuit["status"] == "fail":
                reasons.append(f"{zone} indoor unit height margin {circuit['margin_mm']:g} mm")
        # Each family has a common fixed vertical datum. Check every plan's duct lengths separately.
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
    if guarded:
        issued["shortest_run_mm"] = round(min(short_runs), 4)
    issued.update(
        model_sha256=origin, evaluated_count=len(saved["candidates"]), excluded_count=len(exclusions),
        original_feasible_count=saved["feasible_count"],
        remaining_count=sum(row["feasible"] and row["id"] not in exclusions for row in saved["candidates"]),
        basis=("Assume a centred casing. Check both clear lengths, casing gaps and service access."
               if guarded else indoor_height.BOUND), field_verified=False, construction_approved=False,
    )
    return issued, exclusions
