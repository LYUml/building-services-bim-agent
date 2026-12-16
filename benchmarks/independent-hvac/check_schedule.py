"""Read-only development replay of the imposed hours on an issued IFC split study."""

from contextlib import closing
from datetime import date, timedelta
import json
import math
from pathlib import Path
import sqlite3
import sys

import numpy as np

from check_hourly import collect
from check_program import read, require, sha
from measurements import annual
from pythermalcomfort.models import pmv_ppd_iso


def match(actual, expected, label):
    require(np.allclose(actual, expected, rtol=1e-7, atol=1e-6), label)


def events(inputs, declared, calendar, awake, duties, *, observed=None):
    month = np.array(calendar)[awake, 1]
    active_heat, active_cool = [q[awake] > 0 for q in duties]
    for test, speed in [("comfort", 0.10), ("sensitivity", 0.20)]:
        t, r, h = [inputs[n][awake] for n in ("db_c", "mrt_c", "rh_pct")]
        result = pmv_ppd_iso(
            tdb=t,
            tr=r,
            vr=speed,
            rh=h,
            met=1.1,
            clo=np.where((month >= 5) & (month <= 9), 0.6, 1),
            round_output=False,
            limit_inputs=True,
        )
        ok = np.isfinite(result.pmv) & np.isfinite(result.ppd)
        misses = ok & ((abs(result.pmv) > 0.5) | (result.ppd > 10))
        cold = misses & (result.pmv < 0)
        if observed is not None:
            states = np.full(len(t), "P")
            states[~ok] = "?"
            states[misses] = "W"
            states[cold] = "C"
            observed[test] = dict(
                states="".join(states.tolist()),
                readings=np.column_stack((t, r, h, result.pmv, result.ppd)),
            )
        expected = {
            "cold_h": cold.sum(),
            "warm_h": (misses & (result.pmv > 0)).sum(),
            "unknown_h": (~ok).sum(),
            "heating_h": (misses & active_heat).sum(),
            "cooling_h": (misses & active_cool).sum(),
            "cycling_both_h": (misses & active_heat & active_cool).sum(),
            "inactive_h": (misses & ~(active_heat | active_cool)).sum(),
            "colder_surfaces_h": (cold & (r < t)).sum(),
            "dry_h": (misses & (h < 30)).sum(),
            "humid_h": (misses & (h > 70)).sum(),
            "required_h": 2628,
            "shortfall_h": max(0, 2628 - int((ok & ~misses).sum())),
        }
        q = declared[test]
        for field, n in expected.items():
            require(q[field] == n, "Comfort classification " + field)
        if not misses.any():
            require(q["worst"] is None, "Unexpected discomfort")
            continue
        i = int(np.argmax(np.where(misses, result.ppd, -1)))
        worst = q["worst"]
        require(
            worst["hour_ending"] == np.where(awake)[0][i] + 1, "Worst occupied hour"
        )
        for field, value in (
            ("ppd_pct", result.ppd),
            ("pmv", result.pmv),
            ("air_c", t),
            ("radiant_c", r),
            ("rh_pct", h),
        ):
            match(worst[field], value[i], "Worst hour " + field)


def permitted(config):
    points = sorted(config["heating_c"])
    if "refine_step_c" in config:
        step = round(config["refine_step_c"] * 100)
        require(step >= 1 and step / 100 == config["refine_step_c"], "Step resolution")
        i = 1
        while 2300 + i * step < round(max(config["heating_c"]) * 100):
            v = (2300 + i * step) / 100
            if v not in points:
                points.append(v)
            i += 1
            require(i <= 6, "Refinement limit")
    require(len(points) <= 6 and all(23 < t < 24 for t in points), "Warmup limits")
    return points


def startup_days(heating, cooling, slots):
    """Independently reconstruct daily coil observations on the comparison clock."""
    require(slots == list(range(min(slots), 9)) and min(slots) >= 6, "Start hours")
    hot, cold = [a.reshape(365, 24) for a in (heating, cooling)]
    require(np.all(hot >= 0) and np.all(cold >= 0), "Coil sign")
    start = slice(slots[0] - 1, 8)
    both = (hot > 0) & (cold > 0)
    indices = [
        int(d * 24 + h + slots[0])
        for d, h in zip(*np.where(both[:, start]), strict=True)
    ]
    return dict(
        mixed_h=len(indices),
        mixed_hour_ending=indices,
        year_mixed_h=int(np.count_nonzero(both)),
        first_occupied_cooling_days=int(
            np.count_nonzero((hot[:, 7] > 0) & (cold[:, 8] > 0))
        ),
        heating_thermal_kwh=float(hot[:, start].sum() / 3600000),
        cooling_thermal_kwh=float(cold[:, start].sum() / 3600000),
    )


def replay(root, mode, trial=None, *, observed=None):
    """Reconstruct the fixed comparison electricity basis from hourly thermal meters."""
    folder = root / "energy" if trial is None else root / "Control" / str(trial)
    sql = folder / mode / "eplusout.sql"
    result = read(folder / "annual.json")[mode]
    original = sha(sql)
    require(original == result["sql_sha256"], "SQL identity")
    model = read(root / "inputs/building.json")
    brief = read(root / "inputs/brief.json")
    overrides = brief["room_program"]["rooms"]
    study = read(root / "plan.json").get("control_study")
    if trial is not None:
        require(
            sha(folder / "annual.json") == study["attempts"][trial]["annual_sha256"],
            "Trial identity",
        )
    option = None
    if study:
        index = study["selected"] if trial is None else trial
        option = study["attempts"][index].get("radiant")
        minute = study["attempts"][index].get("minute_reference")
        if minute is not None:
            require(
                minute == study["selected"]
                and trial is not None
                and trial > minute
                and study["radiant"]["refinement"]["reference"] == trial
                and option is None,
                "Mismatched air-only sensitivity",
            )
            index = minute
        if option:
            require(
                trial is not None
                and index > study["selected"]
                and study["radiant"]["baseline"] == study["selected"]
                and study["radiant"]["installed"] is False,
                "Water trial changed the issued plant",
            )
            index = study["selected"]
        preheat = study["attempts"][index].get("preheat", {})
    else:
        preheat = {}
    inputs = {q["key"]: q for q in model["zones"]}
    columns = {}
    starts = {}
    startup = brief.get("control_study", {}).get("preheat", {})
    verify_start = "startup" in result or "refine_step_c" in startup
    with closing(sqlite3.connect(sql.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        calendar = db.execute(
            "SELECT Year, Month, Day, Hour FROM Time WHERE IntervalType=1 "
            "AND COALESCE(WarmupFlag,0)=0 ORDER BY TimeIndex"
        ).fetchall()
        require(
            calendar
            == [
                (2025, d.month, d.day, h)
                for i in range(365)
                for d in [date(2025, 1, 1) + timedelta(days=i)]
                for h in range(1, 25)
            ],
            "Incomplete local standard time year",
        )
        hours = np.array(calendar)[:, 3]
        awake = (hours > 8) & (hours <= 17)
        on = (hours > 5) & (hours <= 18)

        values = collect(db)

        match(values("OCCUPIED", "Schedule Value"), awake, "People clock")
        match(values("RUNNING", "Schedule Value"), on, "Air clock")
        area = dict(db.execute("SELECT ZoneName, FloorArea FROM Zones"))
        require(
            area.keys() == inputs.keys() == result["zones"].keys(), "Room population"
        )
        fan = np.zeros(8760)
        compressors = np.zeros(8760)
        for k, room in inputs.items():
            match(area[k], room["net_area_m2"], k + " area")
            use = room["kind"]
            density = 20 if use in ("BEDROOM", "LIVING_ROOM") else 8
            require(
                use in ("BEDROOM", "LIVING_ROOM", "CONTROL"), "Check use separately"
            )
            count = overrides.get(room["id"], {}).get(
                "people", math.ceil(area[k] / density)
            )
            rate = (count * 5 + 0.3 * area[k]) / 1000
            for label, var, w in [
                ("SENSIBLE", "Convective Heating", 70),
                ("LATENT", "Latent Gain", 45),
            ]:
                match(
                    values(k + label, "Other Equipment " + var + " Energy"),
                    count * w * 3600 * awake,
                    k + label,
                )
            match(
                values(k, "Zone Ventilation Standard Density Volume Flow Rate"),
                rate * on,
                k + " ventilation",
            )
            vent = values(k, "Zone Ventilation Fan Electricity Energy")
            pressure = 100
            if "ventilation_pressure" in brief.get("control_study", {}):
                policy = brief["control_study"]["ventilation_pressure"]
                decision = study["ventilation_pressure"]
                require(policy == decision["policy"], "Pressure authority")
                proposed = study["attempts"][index].get("fan_pa", {})
                if trial is None:
                    require(proposed == decision["selected_pa"], "Pressure choice")
                pressure = proposed.get(k, pressure)
                require(policy["minimum_pa"] <= pressure <= 100, "Pressure range")
            match(vent, 2 * rate * pressure / 0.5 * 3600 * on, k + " ventilation fans")
            recirc = values(k + " PTHP SUPPLY FAN", "Fan Electricity Energy")
            match(recirc[~on], 0, k + " fan stop")
            fan += vent + recirc
            duties = []
            for part, target, label, cop in [
                ("Heating", 23, "Heating", 2.75),
                ("Cooling", 24, "Total Cooling", 3.0),
            ]:
                if part == "Heating" and k in preheat:
                    authority = brief["control_study"]["preheat"]
                    enabled = np.isin(hours, authority["hours_ending"])
                    require(
                        preheat[k] in permitted(authority)
                        and np.all(on[enabled])
                        and not awake[enabled].any(),
                        "Preheat authority",
                    )
                    target = np.where(enabled, preheat[k], 23)
                match(
                    values(k, "Zone Thermostat " + part + " Setpoint Temperature"),
                    target,
                    k + " " + part,
                )
                q = values(
                    k + " PTHP " + part.upper() + " COIL",
                    part + " Coil " + label + " Energy",
                )
                match(q[~on], 0, k + " coil stop")
                duties.append(q)
                compressors += q / cop
            if verify_start:
                starts[k] = startup_days(*duties, startup["hours_ending"])
                stated = result["startup"][k]
                case = study["attempts"][study["selected"] if trial is None else trial]
                if mode in ("ground", "partition"):
                    require(
                        trial is None
                        and mode not in case["cases"]
                        and mode + "_study" in brief["ifc"],
                        mode + " sensitivity must follow selection",
                    )
                else:
                    require(
                        case["cases"][mode]["startup"] == result["startup"],
                        "Coil decision evidence",
                    )
                for field, v in starts[k].items():
                    if field.endswith("_kwh"):
                        match(stated[field], v, "Coil energy")
                    else:
                        require(stated[field] == v, "Coil hours " + field)
            match(
                values(k + " PTHP SUPP HEATING COIL", "Heating Coil Heating Energy"),
                0,
                k + " backup",
            )
            columns[k] = {
                name: values(k, "Zone " + var)
                for name, var in [
                    ("db_c", "Mean Air Temperature"),
                    ("mrt_c", "Mean Radiant Temperature"),
                    ("rh_pct", "Air Relative Humidity"),
                    ("heat_unmet_h", "Heating Setpoint Not Met Time"),
                    ("cool_unmet_h", "Cooling Setpoint Not Met Time"),
                ]
            }
            if "comfort_hours" in result:
                trace = (
                    {} if observed is not None or "occupied_states" in result else None
                )
                events(
                    columns[k],
                    result["comfort_hours"][k],
                    calendar,
                    awake,
                    duties,
                    observed=trace,
                )
                if "occupied_states" in result:
                    require(
                        result["occupied_states"].keys() == inputs.keys()
                        and result["occupied_states"][k]
                        == {t: q["states"] for t, q in trace.items()},
                        "Hourly occupied states " + k,
                    )
                if observed is not None:
                    observed[k] = trace
        match(fan, values(None, "Fans:Electricity"), "Fan meter")
        effective = (fan + compressors) / 3600000
        engine = (
            sum(
                values(None, p + ":Electricity") for p in ["Heating", "Cooling", "Fans"]
            )
            / 3600000
        )
        if option:
            water = values(None, "DistrictHeatingWater:Facility")
            pump = values(None, "Pumps:Electricity")
            match(water[~on], 0, "Unscheduled heating")
            match(pump[~on], 0, "Unscheduled pumping")
            effective += (water / 2.75 + pump) / 3600000
            engine += pump / 3600000
        target = engine
        if "electricity_basis" in brief["simulation"]:
            rule = result["electricity_basis"]
            require(
                rule == brief["simulation"]["electricity_basis"]
                and rule["heating_cop"] == 2.75
                and rule["cooling_cop"] == 3.0
                and rule["method"] == "constant_effective_cop",
                "Common comparison method",
            )
            match(result["hourly_hvac_kwh"], effective, "Hourly HVAC at fixed COP")
            match(result["hvac_peak_hour_kw"], effective.max(), "Hourly peak")
            match(result["peak_hour_ending"], int(effective.argmax()) + 1, "Peak hour")
            dx = result["engine_electricity"]
            match(dx["hvac_kwh"], engine.sum(), "DX electricity")
            match(dx["hvac_peak_hour_kw"], engine.max(), "DX peak")
            target = effective
        match(target.sum(), result["hvac_kwh"], "Annual HVAC electricity")
        match(target[~on].sum(), result["operation"]["off_kwh"], "Off hours")
        match(
            target[awake].sum(),
            result["operation"]["occupied_kwh"],
            "Occupied electricity",
        )
        match(
            target[on & ~awake].sum(),
            result["operation"]["unoccupied_on_kwh"],
            "Other hours",
        )
        all_uses = (
            target
            + sum(
                values(None, p + ":Electricity")
                for p in ["InteriorLights", "InteriorEquipment"]
            )
            / 3600000
        )
        match(all_uses.sum(), result["total_kwh"], "Total electricity")
        match(all_uses.max(), result["peak_hour_kw"], "Total electricity peak")
        match(
            np.bincount(np.array(calendar)[:, 1], weights=all_uses)[1:],
            result["meters"]["Electricity:Facility"]["monthly_kwh"],
            "Monthly totals",
        )
    metrics, rooms = annual(
        {
            "hour": list(range(1, 8761)),
            "hvac_electric_kwh": effective,
            "zones": columns,
        },
        {k: dict(occupied_ending_hours=list(range(9, 18))) for k in inputs},
    )
    for k, record in rooms.items():
        z = result["zones"][k]
        require(
            record["inside_h"]
            == [z[t]["inside_hours"] for t in ("comfort", "sensitivity")],
            k + " PMV and PPD",
        )
        match(
            record["unmet_h"],
            z["unmet_heating_h"] + z["unmet_cooling_h"],
            k + " occupied unmet time",
        )
    require(sha(sql) == original, "SQL changed while reading")
    return dict(
        metrics=metrics,
        startup=starts,
        rooms=rooms,
        site_kwh=float(all_uses.sum()),
        engine_hvac_kwh=float(engine.sum()),
        failed=sorted(
            k for k, r in rooms.items() if r["comfort_pct"] < 80 or r["unmet_h"] > 120
        ),
    )


def verify(root):
    modes = ("base", "near_rating")
    issued = {m: replay(root, m) for m in modes}
    cfg = read(root / "inputs/brief.json").get("control_study", {})
    if "preheat" not in cfg:
        return issued
    require(
        not cfg["heating_c"] and not cfg.get("solar_control"),
        "Use the fixed occupied study",
    )
    study = read(root / "plan.json")["control_study"]
    selected = study["selected"]
    if "refine_step_c" in cfg["preheat"] and any(
        a.get("preheat") for a in study["attempts"]
    ):
        require(
            [
                a["heating_c"]
                for a in study["attempts"][1:]
                if "fan_pa" not in a
                and "radiant" not in a
                and "minute_reference" not in a
            ]
            == permitted(cfg["preheat"]),
            "Missing startup alternative",
        )
    rows = []
    for i, attempt in enumerate(study["attempts"]):
        if "cases" not in attempt:
            require(i != selected and attempt["reasons"], "Missing selected case")
            rows.append(None)
            continue
        case = {m: replay(root, m, i) for m in modes}
        rows.append(case)
        if "minute_reference" in attempt:
            require(
                i != selected and attempt["reasons"], "Minute case must stay separate"
            )
            continue
        initial_index = 0
        if "radiant" in attempt:
            initial_index = study["radiant"]["baseline"]
            refinement = study["radiant"].get("refinement", {})
            if any(t["index"] == i for t in refinement.get("trials", [])):
                initial_index = refinement["reference"]
        for m in modes:
            for k, start in case[m]["startup"].items():
                was = rows[initial_index][m]["startup"][k]
                if (
                    start["mixed_h"] > was["mixed_h"]
                    or start["year_mixed_h"] > was["year_mixed_h"]
                ):
                    require(
                        i != selected
                        and f"{m} {k} heating and cooling" in attempt["reasons"],
                        "Startup regression " + k,
                    )
        if i == selected:
            for m in modes:
                require(
                    case[m]["rooms"] == issued[m]["rooms"],
                    "Installed comfort differs from trial",
                )
                require(
                    case[m]["startup"] == issued[m]["startup"],
                    "Installed startup differs from trial",
                )
                for k in ("hvac_kwh", "peak_kw"):
                    match(
                        case[m]["metrics"][k], issued[m]["metrics"][k], "Installed " + k
                    )
                if selected:
                    require(not issued[m]["failed"], "Adopted failing option")
                    require(
                        case[m]["site_kwh"] - rows[0][m]["site_kwh"]
                        <= cfg["max_extra_kwh"] + 1e-6,
                        "Annual allowance",
                    )
                    require(
                        case[m]["metrics"]["peak_kw"] - rows[0][m]["metrics"]["peak_kw"]
                        <= cfg["preheat"]["max_extra_peak_kw"] + 1e-6,
                        "Peak allowance",
                    )
                    for k, room in case[m]["rooms"].items():
                        initial = rows[0][m]["rooms"][k]
                        require(
                            all(
                                a >= b
                                for a, b in zip(
                                    room["inside_h"], initial["inside_h"], strict=True
                                )
                            )
                            and room["unmet_h"] <= initial["unmet_h"] + 1e-6,
                            "Unchanged room regression " + k,
                        )
        if any(case[m]["failed"] for m in modes):
            require(attempt["reasons"], "Unreported comfort failure")
    require(0 <= selected < len(rows), "Missing decision")
    return dict(**issued, selected=selected, trials=rows)


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), allow_nan=False, indent=2))
