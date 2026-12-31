"""Read the full calendar and reconcile the simulated inlets, loads and electricity."""

from contextlib import closing
import sqlite3
import numpy as np

from bsa.roomair import annual_checks, hourly_meters, program
from .routed_envelope import RATINGS
from . import routed_moisture, routed_condensate


def peak(con, key, series, limit, units="W"):
    rows = con.execute(
        """SELECT x.MaxValue FROM ReportExtendedData x
        JOIN ReportData r USING(ReportDataIndex)
        JOIN ReportDataDictionary d USING(ReportDataDictionaryIndex)
        WHERE d.KeyValue='EMS' AND d.Name=? AND d.Units=? AND d.ReportingFrequency='Run Period'""",
        (key, units),
    ).fetchall()
    if len(rows) != 1 or not series.max() - 1e-5 <= rows[0][0] <= limit + 1e-5:
        raise ValueError("Annual equipment limit " + key)
    return rows[0][0]


def system(con, r, b, val, on, awake):
    s = b["simulation"]
    k = r["key"]
    data = {}
    total = np.zeros(len(on))
    for name, dev in r["machines"].items():
        rec = dict(dev, fan_kwh=float(on.sum() * dev["fan_w"] / 1000))
        total += on * dev["fan_w"]
        data[name] = rec
        if name == "Exhaust":
            continue
        prefix = k + " " + name
        loads = {}
        peaks = {}
        for q, field in RATINGS.items():
            v = loads[q] = val("EMS", prefix + q, "W")
            if np.any(v < -1e-6) or np.any(v[~on] > 1e-6):
                raise ValueError("Invalid annual thermal energy " + prefix + q)
            peaks[field] = peak(con, prefix + q, v, dev[field])
        annual_checks.equal(
            loads["Cooling"],
            loads["Sensible"] + loads["Latent"],
            prefix + " total cooling",
        )
        if name == "Local" and "dry_rh" in r["targets"]:
            heat = val("EMS", prefix + "Reheat", "W")
            if (
                np.any(heat < 0)
                or np.any(heat[~on] > 0)
                or np.any((heat > 0) & (loads["Cooling"] <= 0))
            ):
                raise ValueError("Invalid integrated heater dispatch " + k)
            peaks["reheat_w"] = peak(con, prefix + "Reheat", heat, dev["reheat_w"])
            rec.update(reheat_kwh=float(heat.sum() / 1000))
            total += heat
        ratio = val("EMS", prefix + "Limited", "")
        water = val("EMS", prefix + "Water", "kg/s")
        maximum = peak(con, prefix + "Water", water, dev["latent_w"] / 2501000, "kg/s")
        rec["condensate"] = routed_condensate.summary(
            dev,
            water,
            on,
            maximum,
            loads["Latent"],
            val("EMS", prefix + "VaporCorrection", "W"),
            s["min_coil_c"],
        )
        if np.any(ratio < 0) or np.any(ratio > on + 1e-7):
            raise ValueError("Annual limit hours " + prefix)
        total += (
            loads["Cooling"] / s["base_cooling_cop"]
            + loads["Heating"] / s["base_heating_cop"]
        )
        rec.update(
            peak=peaks,
            thermal_kwh={q: float(v.sum() / 1000) for q, v in loads.items()},
            limited_h=float(ratio.sum()),
            occupied_limited_h=float(ratio[awake].sum()),
        )
    return data, total / 1000


def zone(con, r, b, val, month, on, awake):
    s = b["simulation"]
    k = r["key"]
    gains = program.requirements(r, b, central=True)
    for suffix, code, key in (
        ("SENSIBLE", program.SENSIBLE, "sensible_w"),
        ("LATENT", program.LATENT, "latent_w"),
    ):
        annual_checks.equal(val(k + suffix, code) / 3600, awake * gains[key], k + " " + key)
    machines, hvac = system(con, r, b, val, on, awake)
    oa = machines.get("Outside", {}).get("m3h", 0) / 3.6
    rate = machines["Local"]["m3h"] / 3.6 + oa

    def inlet(name, u):
        return val(k + "INLET", "System Node " + name, u)

    flow = inlet("Mass Flow Rate", "kg/s")
    annual_checks.equal(flow, rate * b["loads"]["rho"] * 0.001 * on, k + " mass")
    for name, u, q, unit in (
        ("Temperature", "C", "Supply", "C"),
        ("Humidity Ratio", "kgWater/kgDryAir", "Humidity", "kg/kg"),
    ):
        annual_checks.equal(inlet(name, u)[on], val("EMS", k + " " + q, unit)[on], k + " " + q)
    t = val(k, "Zone Mean Air Temperature", "C")
    mrt = val(k, "Zone Mean Radiant Temperature", "C")
    rh = val(k, "Zone Air Relative Humidity", "%")
    low = val(k, "Zone Heating Setpoint Not Met Time", "hr")
    high = val(k, "Zone Cooling Setpoint Not Met Time", "hr")
    if min(low.min(), high.min()) < 0 or np.max(low + high) > 1.00001:
        raise ValueError("Invalid annual unmet hours " + k)
    unmet = float((low + high)[awake].sum())
    issues = []
    if unmet > s["unmet_h_limit"]:
        issues.append("heating" if low[awake].sum() > high[awake].sum() else "cooling")
    comfort = {}
    for name, field in (("comfort", "vr_ms"), ("sensitivity", "sensitivity_ms")):
        result = annual_checks.comfort(t, mrt, rh, month, awake, s, s[field])
        if result["status"] != "pass":
            issues.append(name)
        comfort[name] = result
    moisture = {}
    if "humidity" in s:
        moisture["humidity"] = routed_moisture.summary(s, rh, awake)
        if moisture["humidity"]["exceeded"]:
            issues.append("humidity")
    if "intake_coils" in s and "Outside" in machines:
        if (
            machines["Outside"]["occupied_limited_h"]
            > s["intake_coils"]["allowance_h"] + 1e-7
        ):
            issues.append("intake")
    pending = []
    if oa + 1e-5 < gains["outdoor_lps"]:
        pending.append("outdoor path")
    if not r["paired"]:
        pending.append("outdoor plant")

    def span(v):
        return [float(v[awake].min()), float(v[awake].max())]

    return dict(
        zone=k,
        people=gains["people"],
        targets=r["targets"],
        units=machines,
        required_outdoor_lps=gains["outdoor_lps"],
        modelled_outdoor_lps=oa,
        unmet_h=unmet,
        heat_unmet_h=float(low[awake].sum()),
        cool_unmet_h=float(high[awake].sum()),
        occupied_c=span(t),
        radiant_c=span(mrt),
        occupied_rh=span(rh),
        hvac_kwh=float(hvac.sum()),
        peak_kw=float(hvac.max()),
        issues=issues,
        pending=pending,
        **moisture,
        **comfort,
    ), hvac


def summary(con, rooms, b):
    month, hours, val = hourly_meters.series(con)
    s = b["simulation"]
    on = np.isin(hours, s["operating_hours"])
    awake = np.isin(hours, s["awake_hours"])
    areas = {
        k: (a, v)
        for k, a, v in con.execute("SELECT ZoneName,FloorArea,Volume FROM Zones")
    }
    if set(areas) != {r["key"] for r in rooms} or len(areas) != len(rooms):
        raise ValueError("Annual inventory mismatch")
    system_kw = np.zeros(len(hours))
    results = {}
    for r in rooms:
        a = r["sim_area_m2"]
        annual_checks.equal(areas[r["key"]], [a, a * r["h"]], r["key"] + " volume")
        z, kw = zone(con, r, b, val, month, on, awake)
        results[r["id"]] = z
        system_kw += kw
    area = sum(v[0] for v in areas.values())
    plug = val(None, "Electricity:Facility") / 3600000
    annual_checks.equal(
        plug,
        np.where(awake, 1, s["gain_fraction_off"])
        * area
        * b["loads"]["internal_w_m2"]
        / 1000,
        "annual area gains",
    )
    annual_checks.equal(
        val(None, "Electricity:Facility", freq="Monthly") / 3600000,
        np.bincount(month, weights=plug)[1:],
        "monthly lighting + plugs",
    )
    annual_checks.equal(
        val(None, "Electricity:Facility", freq="Run Period") / 3600000,
        plug.sum(),
        "annual lighting + plugs",
    )
    return dict(
        hours=len(hours),
        occupied_h=int(awake.sum()),
        on_h=int(on.sum()),
        area_m2=area,
        hvac_kwh=float(system_kw.sum()),
        peak_kw=float(system_kw.max()),
        peak_hour_ending=int(np.argmax(system_kw)) + 1,
        lights_equipment_kwh=float(plug.sum()),
        monthly_hvac_kwh=np.bincount(month, weights=system_kw)[1:].tolist(),
        rooms=results,
        failed=sorted(k for k, v in results.items() if v["issues"]),
        wet_without_drain=sorted(
            unit["tag"]
            for room in results.values()
            for unit in room["units"].values()
            if unit.get("condensate", {}).get("peak_kg_h", 0) > 0
            and "drain" not in unit
        ),
        missing_paths=sorted(
            k for k, v in results.items() if "outdoor path" in v["pending"]
        ),
        missing_plant=sorted(
            k for k, v in results.items() if "outdoor plant" in v["pending"]
        ),
    ), system_kw


def review(out, rooms, b):
    warnings = annual_checks.reviewed_warnings(out / "eplusout.err")
    with closing(
        sqlite3.connect((out / "eplusout.sql").as_uri() + "?mode=ro", uri=True)
    ) as con:
        data, hourly = summary(con, rooms, b)
    data.update(warnings=warnings, field_verified=False, design_accepted=False)
    return data, hourly
