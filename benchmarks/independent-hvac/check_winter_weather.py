"""Independent EPW replay for the split study, using unmodified upstream PsychroLib."""

import csv
from importlib.util import find_spec
from pathlib import Path
from datetime import datetime, timedelta

from check_program import require, sha

UPSTREAM = "37e08506bdc2e652a77026e7107ece7eaabb1c40997b563b88fe2951385aefdf"


def observations(root, brief, record):
    source = find_spec("psychrolib")
    require(
        source and source.origin and sha(Path(source.origin)) == UPSTREAM,
        "Provide pinned PsychroLib in the review environment",
    )
    import psychrolib as psy

    psy.SetUnitSystem(psy.SI)
    path = root / "energy/base/climate.epw"
    sim = brief["simulation"]
    require(record["epw_sha256"] == sim["epw_sha256"] == sha(path), "EPW identity")
    with path.open(encoding="latin1", newline="") as f:
        data = list(csv.reader(f))[8:]
    require(len(data) == 8760, "Annual weather")
    matches = []
    active = {}
    for h, row in enumerate(data, 1):
        start = datetime(2025, 1, 1) + timedelta(hours=h - 1)
        require(
            tuple(map(int, row[1:4])) == (start.month, start.day, start.hour + 1),
            "EPW ordering",
        )
        dry, dew, pressure = map(float, (row[6], row[7], row[9]))
        design = dry == brief["loads"]["cold_c"]
        running = start.hour + 1 in sim["operating_hours"]
        if not (design or (running and dry <= 6)):
            continue
        require(-70 < dew <= dry and 31000 < pressure < 120000, "Weather evidence")
        wet = psy.GetTWetBulbFromTDewPoint(dry, dew, pressure)
        if design:
            matches.append((wet, h, running))
        if running and dry <= 6:
            active[h] = (dry, wet)
    require(
        not record["missing"]
        and len(active) == record["valid_cold_operating_h"]
        and len(matches) == record["design_match_count"]
        and sum(t[2] for t in matches) == record["design_operating_match_count"]
        and sim["operating_hours"] == record["operating_hours_ending"],
        "Clock or count",
    )
    minimum = record["minimum_at_design"]
    if matches:
        wet, h, running = min(matches)
        require(
            minimum["hour_ending"] == h
            and minimum["operating"] == running
            and abs(minimum["wet_c"] - wet) < 0.00052,
            "Lowest design WB",
        )
    else:
        require(minimum is None, "Invented design match")
    use = (
        brief["split"].get("winter_duty", {}).get("method") == "minimum_coincident_epw"
    )
    require(
        record["selection_uses_epw"] is use and (not use or matches),
        "Selection authority",
    )
    return active


def operating(
    active,
    record,
    key,
    total_per_pair,
    brief,
    room,
    k,
    controls,
    trial,
    capacity,
    grid,
    content,
):
    target = brief["loads"]["cold_c"]
    factor = brief["loads"]["margin"]
    heat = controls.get("heat_c", {}).get(k, brief["loads"]["heat_c"])
    early = trial.get("preheat", {}).get(k, heat)
    periods = brief.get("control_study", {}).get("preheat", {}).get("hours_ending", [])
    values = []
    missing = 0
    for h, (dry, wet) in active.items():
        db = early if 1 + (h - 1) % 24 in periods else heat
        if not (-15 <= wet <= 6 and 20 <= db <= 25):
            missing += 1
            continue
        load = total_per_pair * (db - dry) / (room - target)
        available = capacity(grid, db, wet)
        net = min(available, grid[20][6]) - load
        values.append((net, h, dry, wet, db, load, available))
    gap = sum(v[0] < 0 for v in values)
    colder = sum(v[0] < 0 and v[2] < target for v in values)
    reserve = sum(v[2] >= target and v[0] < (factor - 1) * v[5] for v in values)
    r = record["circuits"][key]
    require(
        r["outside_chart_h"] == missing
        and r["unfactored_shortfall_h"] == gap
        and r["colder_than_design_shortfall_h"] == colder
        and r["within_design_reserve_shortfall_h"] == reserve,
        "Weather counts " + key,
    )
    c = r["governing"]
    if not values:
        require(c is None, "Unsupported weather result")
        return
    net, h, dry, wet, db, loss, chart = min(values)
    # Upstream convergence is 0.001 C, enough for the same 0.1 W review scale.
    require(
        c["hour_ending"] == h
        and c["room_c"] == db
        and dry == c["dry_c"]
        and abs(c["wet_c"] - wet) < 0.00052
        and abs(loss - c["loss_w"]) < 1e-5
        and abs(net - c["balance_w"]) < 0.1
        and abs(chart - c["chart_w"]) < 0.1,
        "Governing condition " + key,
    )
    row = f"{key} {h} {dry:.2f} {c['wet_c']:.2f} {loss:.1f} {c['chart_w']:.1f} {c['balance_w']:.1f} {gap} {colder} {reserve} {missing}"
    require(content.count(row) == 1, "Reported weather values " + key)
