"""Size survey rooms and report design-day targets without running a weather file."""

from math import fsum

from bsa.unit_selection import capacity, temperatures
from . import choices, planning, screens, zones


def _entry(room, row, brief):
    if row["key"] != room["key"] or row["room"] != room["id"]:
        raise ValueError("Sizing references do not match the room survey")
    thermal = {
        label + "_" + key: source[key]
        for label, source in (("load", row), ("required", row["required_w"]), ("rated", row["rated_w"]))
        for key in capacity.DUTIES
    }
    return dict(
        zone=room["key"],
        floor=room["floor"],
        room_id=room["id"],
        use=room["kind"],
        net_m2=room["net_area_m2"],
        height_m=room["h"],
        facade_m=room["facade_m"],
        glass_m2=room["glass_m2"],
        indoor=row["indoor"],
        outdoor=row["outdoor"],
        margin_factor=brief["loads"]["margin"],
        heat_c=temperatures.heating(room, brief),
        cool_c=temperatures.cooling(room, brief),
        **thermal,
        capacity_pass=row["capacity_pass"],
        supply_l_s=row["q_lps"],
        coverage_fraction=row["coverage"],
        geometry_pass=row["geometry_screen"],
        annual_simulated=False,
    )


def prepare(model, config, settings=None):
    """Resolve exactly the same controls, loads and placements as the annual evaluator."""
    choices.validate(config)
    rooms, _ = planning.measure(model, config["brief"])
    zones.validate(config, rooms)
    if settings is None:
        settings = zones.expand(config, config["baseline"])
    brief, rank = choices.resolve(config, settings)
    rooms, plan = planning.plan(model, brief, rank)
    rows = plan["rooms"]
    records = [_entry(room, t, brief) for room, t in zip(rooms, rows, strict=True)]
    failures = []
    taps = {}
    for row in rows:
        k = row["key"]
        failures.extend(screens.failures(k, row))
        other = screens.other_speeds(row)
        if other:
            taps[k] = other

    summary = dict(
        scope=plan["scope"],
        annual_simulated=False,
        alternate_speed_review_l_s=taps,
        required_cooling_kw=fsum(r["required_cooling_w"] for r in records) / 1000,
        installed_cooling_kw=fsum(r["rated_cooling_w"] for r in records) / 1000,
        required_heating_kw=fsum(r["required_heating_w"] for r in records) / 1000,
        installed_heating_kw=fsum(r["rated_heating_w"] for r in records) / 1000,
    )
    return brief, settings, plan, records, summary, failures
