"""Read-only development replay of the imposed hours on an issued IFC split study."""

from contextlib import closing
from datetime import date, timedelta
import json
import math
from pathlib import Path
import sqlite3
import sys

import numpy as np

from check_controls import hourly
from check_program import read, require, sha
from measurements import annual
from pythermalcomfort.models import pmv_ppd_iso


def match(actual, expected, label):
    require(np.allclose(actual, expected, rtol=1e-7, atol=1e-6), label)


def events(inputs, declared, calendar, awake, duties):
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


def replay(root, mode, trial=None):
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
    preheat = (
        study["attempts"][study["selected"] if trial is None else trial].get(
            "preheat", {}
        )
        if study
        else {}
    )
    inputs = {q["key"]: q for q in model["zones"]}
    columns = {}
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

        def values(key, name):
            return hourly(db, key, name)[2]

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
            match(vent, 2 * rate * 100 / 0.5 * 3600 * on, k + " ventilation fans")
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
                        preheat[k] in authority["heating_c"]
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
                events(columns[k], result["comfort_hours"][k], calendar, awake, duties)
        match(fan, values(None, "Fans:Electricity"), "Fan meter")
        effective = (fan + compressors) / 3600000
        engine = (
            sum(
                values(None, p + ":Electricity") for p in ["Heating", "Cooling", "Fans"]
            )
            / 3600000
        )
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
    rows = []
    for i, attempt in enumerate(study["attempts"]):
        if "cases" not in attempt:
            require(i != selected and attempt["reasons"], "Missing selected case")
            rows.append(None)
            continue
        case = {m: replay(root, m, i) for m in modes}
        rows.append(case)
        if i == selected:
            for m in modes:
                require(
                    case[m]["rooms"] == issued[m]["rooms"],
                    "Installed comfort differs from trial",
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
