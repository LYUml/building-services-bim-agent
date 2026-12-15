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


def match(actual, expected, label):
    require(np.allclose(actual, expected, rtol=1e-7, atol=1e-6), label)


def replay(root, mode):
    """Reconstruct the fixed comparison electricity basis from hourly thermal meters."""
    sql = root / "energy" / mode / "eplusout.sql"
    result = read(root / "energy/annual.json")[mode]
    original = sha(sql)
    require(original == result["sql_sha256"], "SQL identity")
    model = read(root / "inputs/building.json")
    brief = read(root / "inputs/brief.json")
    overrides = brief["room_program"]["rooms"]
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
            for part, target, label, cop in [
                ("Heating", 23, "Heating", 2.75),
                ("Cooling", 24, "Total Cooling", 3.0),
            ]:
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
        engine_hvac_kwh=float(engine.sum()),
        failed=sorted(
            k for k, r in rooms.items() if r["comfort_pct"] < 80 or r["unmet_h"] > 120
        ),
    )


if __name__ == "__main__":
    print(
        json.dumps(
            {m: replay(Path(sys.argv[1]), m) for m in ["base", "near_rating"]},
            allow_nan=False,
            indent=2,
        )
    )
