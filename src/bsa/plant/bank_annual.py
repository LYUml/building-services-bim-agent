"""Reconcile every occupied room and shared coil against EnergyPlus SQL."""

from contextlib import closing
import sqlite3
import numpy as np

from bsa.roomair import annual, electricity, energy, program
from . import bank_control, bank_trim, bank_domains
from .wenta import number
from bsa.issue_files import save


def validate(b):
    s = b["simulation"]
    bank_domains.enabled(s)
    for name in ("station", "notes"):
        if not isinstance(s[name], str) or not s[name].strip():
            raise ValueError("Identify climate and control assumptions")
    program.validate_hours(s)
    for name in (
        "shgc",
        "base_cooling_cop",
        "base_heating_cop",
        "met",
        "pmv_limit",
        "ppd_limit",
        "comfort_fraction",
    ):
        number(s[name], name, positive=True)
    for name in (
        "light_w_m2",
        "equipment_w_m2",
        "gain_fraction_off",
        "vr_ms",
        "sensitivity_ms",
        "summer_clo",
        "winter_clo",
        "unmet_h_limit",
    ):
        number(s[name], name)
    p = b["loads"]
    a = b["shared_air"]
    if (
        max(s["shgc"], s["comfort_fraction"], s["gain_fraction_off"]) > 1
        or s["ppd_limit"] > 100
        or abs(s["light_w_m2"] + s["equipment_w_m2"] - p["internal_w_m2"]) > 1e-5
        or p["latent_w_m2"] != 0
        or p["heat_c"] >= p["cool_c"]
        or min(a["design_supply_c"]) < 6
        or a["heat_supply_c"] > 55
    ):
        raise ValueError("Review gain split, thermostat band and project thresholds")
    if "electric_trim" in a:
        spec = a["electric_trim"]
        bank_trim.validate(spec)
        if not a["heat_supply_c"] <= spec["max_outlet_c"] <= 55:
            raise ValueError("Outside electric reheat temperature limits")
    energy.zone_steps(b)


def room_summary(room, r, q, val, b, month, awake, on, share, capacity):
    k = room["key"]
    p = b["loads"]
    s = b["simulation"]
    gains = program.requirements(room, b, central=True)
    for name, code, watt in (
        ("SENSIBLE", program.SENSIBLE, "sensible_w"),
        ("LATENT", program.LATENT, "latent_w"),
    ):
        annual.equal(val(k + name, code) / 3600, awake * gains[watt], k + " " + watt)

    def supply(name, unit):
        return val(k + "INLET", "System Node " + name, unit)

    flow = supply("Mass Flow Rate", "kg/s")
    annual.equal(flow, r["flow_lps"] * p["rho"] * 0.001 * on, k + " airflow")
    delivered = float(flow[awake].min() * 1000 / p["rho"] * share)
    if delivered + 1e-5 < gains["outdoor_lps"]:
        raise ValueError("Annual outdoor shortfall " + k)
    temp = supply("Temperature", "C")
    humidity = supply("Humidity Ratio", "kgWater/kgDryAir")
    annual.equal(humidity[on], q["Humidity"][on], k + " supply moisture")
    delta = temp[on] - q["Supply"][on]
    if capacity:
        heat = q[k]
        if (
            heat.min() < -1e-5
            or heat.max() > capacity + 1e-4
            or np.any(heat[~on] > 1e-5)
        ):
            raise ValueError("Terminal heat range " + k)
        # Bound the sub-hourly product using the permitted supply humidity range.
        if (
            temp[on].max() > b["shared_air"]["electric_trim"]["max_outlet_c"] + 1e-5
            or delta.min() < -1e-5
            or np.any(heat[on] + 0.001 < flow[on] * 1006 * delta)
            or np.any(
                heat[on] - 0.001
                > flow[on] * (1006 + 1860 * b["shared_air"]["room_w"]) * delta
            )
        ):
            raise ValueError("Terminal reheat balance " + k)
    else:
        annual.equal(delta, 0, k + " common discharge")
        heat = np.zeros(len(flow))
    t = val(k, "Zone Mean Air Temperature", "C")
    mrt = val(k, "Zone Mean Radiant Temperature", "C")
    rh = val(k, "Zone Air Relative Humidity", "%")
    low = val(k, "Zone Heating Setpoint Not Met Time", "hr")
    high = val(k, "Zone Cooling Setpoint Not Met Time", "hr")
    if min(low.min(), high.min()) < 0 or np.max(low + high) > 1.00001:
        raise ValueError("Invalid setpoint hours " + k)
    pc = annual.comfort(t, mrt, rh, month, awake, s, s["vr_ms"])
    sensitivity = annual.comfort(t, mrt, rh, month, awake, s, s["sensitivity_ms"])
    unmet = float((high[awake] + low[awake]).sum())
    issues = []
    if unmet > s["unmet_h_limit"]:
        issues.append("heating" if low[awake].sum() > high[awake].sum() else "cooling")
    if pc["status"] != "pass":
        issues.append("comfort")
    return dict(
        people=gains["people"],
        outdoor_lps=gains["outdoor_lps"],
        min_on_lps=delivered,
        supply_lps=r["flow_lps"],
        trim_w=capacity,
        trim_kwh=float(heat.sum() / 1000),
        max_hourly_trim_w=float(heat.max()),
        cool_unmet_h=float(high[awake].sum()),
        heat_unmet_h=float(low[awake].sum()),
        unmet_h=unmet,
        comfort=pc,
        sensitivity=sensitivity,
        occupied_c=[float(t[awake].min()), float(t[awake].max())],
        occupied_rh=[float(rh[awake].min()), float(rh[awake].max())],
        issues=issues,
    )


def summary(con, rooms, banks, b, *, hourly=None):
    month, hour, val = annual.series(con)
    s = b["simulation"]
    awake = np.isin(hour, s["awake_hours"])
    on = np.isin(hour, s["operating_hours"])
    by_key = {r["key"]: r for r in rooms}
    areas = {
        k: (a, v)
        for k, a, v in con.execute("SELECT ZoneName,FloorArea,Volume FROM Zones")
    }
    if areas.keys() != by_key.keys():
        raise ValueError("Annual room inventory")
    for k, r in by_key.items():
        annual.equal(
            areas[k], [r["sim_area_m2"], r["sim_area_m2"] * r["h"]], k + " volume"
        )
    # No separate outdoor ventilation object or HVAC electricity in the zone model.
    facility = val(None, "Electricity:Facility") / 3600000
    area = sum(v[0] for v in areas.values())
    expected = (
        np.where(awake, 1, s["gain_fraction_off"])
        * area
        * b["loads"]["internal_w_m2"]
        / 1000
    )
    annual.equal(facility, expected, "lighting and plug load")
    annual.equal(
        val(None, "Electricity:Facility", freq="Monthly") / 3600000,
        np.bincount(month, weights=facility)[1:],
        "monthly end uses",
    )
    annual.equal(
        val(None, "Electricity:Facility", freq="Run Period")[0] / 3600000,
        facility.sum(),
        "annual end uses",
    )
    systems = {}
    zones = {}
    hvac = np.zeros(len(hour))
    for bank in banks:
        key = "AH" + bank["tag"]
        plant = bank["performance"]["plant"]
        net = bank["network"]
        q = {
            n: val("EMS", key + " " + n, u)
            for n, (_, u) in bank_control.QUANTITIES.items()
        }
        if "startup" in bank:
            q["Limited"] = val("EMS", key + " Limited", "")
        wet = {}
        if "coil_contact" in bank:
            from . import bank_contact

            wet["coil_contact"] = bank_contact.measure(bank, b, val, key, on)
        if any(
            np.any(np.abs(v[~on]) > 1e-5) or (n != "Delta" and v.min() < -1e-5)
            for n, v in q.items()
        ):
            raise ValueError("Negative duty or operation out of schedule " + key)
        annual.equal(
            q["Delta"],
            q["Heating"]
            + q["Reheat"]
            - q["Cooling"]
            + 1000 * on * plant["fan_electric_kw"][0],
            key + " AHU heat balance",
        )
        share = plant.get("outdoor_m3h", plant["q"]) / plant["q"]
        total = np.zeros(len(hour))
        for k, r in bank["rooms"].items():
            cap = sum(
                n["heater_w"]
                for n in net["nodes"].values()
                if n["kind"] == "heater" and n["room"] == k
            )
            if cap:
                q[k] = val("EMS", key + " " + k, "W")
                total += q[k]
            if k in zones:
                raise ValueError("Duplicate room " + k)
            zones[k] = dict(
                room_summary(by_key[k], r, q, val, b, month, awake, on, share, cap),
                unit=key,
            )
        annual.equal(total, q["Branch"], key + " terminal heat")
        fans = sum(plant["fan_electric_kw"]) * on
        cool = q["Cooling"] / 1000
        heat = (q["Heating"] + q["Reheat"]) / 1000
        resistance = q["Reheat"] / 1000 if "heat_rejection" in b["shared_air"] else 0
        power = (
            electricity.service(
                heat - resistance,
                cool,
                s["base_heating_cop"],
                s["base_cooling_cop"],
                fans,
                resistance,
            )
            + total / 1000
        )
        hvac += power
        issues = []
        if q["Overflow"].max() > 0:
            issues.append("capacity")
        if q["StateHold"].max() > 0:
            issues.append("saturation")
        if "prestart" in bank:
            from . import prestart_control

            wet["prestart"] = prestart_control.measure(bank, b, key, q, val, hour)
            if wet["prestart"]["fault_h"] > 0:
                issues.append("prestart")
        peaks = {}
        if "heat_rejection" in b["shared_air"]:
            from . import bank_startup

            unit = next(u for u in b["shared_air"]["units"] if u["id"] == bank["unit"])
            peaks = bank_startup.measure(con, key, unit, q, s)
            if "capacity" not in issues and any(
                v["kw"] > v["limit_kw"] + 1e-7
                for v in peaks["component_peaks"].values()
            ):
                issues.append("capacity")
        systems[key] = dict(
            **wet,
            **peaks,
            reset=bank.get("reset", "centre"),
            model=bank["unit"],
            oa_fraction=share,
            cooling_kwh_th=float(cool.sum()),
            heating_kwh_th=float(heat.sum()),
            central_reheat_kwh_th=float(q["Reheat"].sum() / 1000),
            **(
                dict(
                    resistance_reheat_kwh=float(resistance.sum()),
                    max_hourly_reheat_kw=float(resistance.max()),
                )
                if "heat_rejection" in b["shared_air"]
                else {}
            ),
            local_kwh=float(total.sum() / 1000),
            fans_kwh=float(fans.sum()),
            electric_kwh=float(power.sum()),
            drain_kg=float(q["Drain"].sum() * 3600),
            **(
                dict(peak_drain_kg_h=float(q["Drain"].max() * 3600))
                if "condensate" in b["shared_air"]
                else {}
            ),
            max_hourly_cooling_kw=float(cool.max()),
            max_hourly_heating_kw=float(heat.max()),
            capacity_over_h=float(q["Overflow"].sum()),
            state_hold_h=float(q["StateHold"].sum()),
            issues=issues,
        )
    if zones.keys() != areas.keys():
        raise ValueError("Supply and room inventory mismatch")
    extra = [bank["separate_fan_w"] for bank in banks if "separate_fan_w" in bank]
    ventilation = {}
    if extra:
        if (
            len(extra) != 1
            or not 0 < extra[0] < float("inf")
            or "separate_exhaust" not in b["shared_air"]
        ):
            raise ValueError("Expected a single separate ventilation power allowance")
        load = on * extra[0] / 1000
        hvac += load
        ventilation["separate_fans_kwh"] = float(load.sum())
    if hourly is not None:
        hourly.extend(hvac.tolist())
    failed = {k: r["issues"] for k, r in {**systems, **zones}.items() if r["issues"]}
    return dict(
        **ventilation,
        hours=len(hour),
        occupied_h=int(awake.sum()),
        operating_h=int(on.sum()),
        zone_steps=energy.zone_steps(b),
        vr_ms=s["vr_ms"],
        sensitivity_ms=s["sensitivity_ms"],
        area_m2=area,
        zones=zones,
        systems=systems,
        failed=failed,
        hvac_kwh=float(hvac.sum()),
        hvac_peak_hour_kw=float(hvac.max()),
        hvac_by_month_kwh=np.bincount(month, weights=hvac)[1:].tolist(),
        lights_plugs_kwh=float(facility.sum()),
        scope_kwh=float((hvac + facility).sum()),
        worst_unmet_h=max(t["unmet_h"] for t in zones.values()),
        min_comfort=min(t["comfort"]["fraction"] for t in zones.values()),
        min_sensitivity=min(t["sensitivity"]["fraction"] for t in zones.values()),
        sensitivity_review=[
            k for k, t in zones.items() if t["sensitivity"]["status"] != "pass"
        ],
        measured_airflow=False,
        product_verified=False,
        construction_approved=False,
    )


def review(out, rooms, banks, b, *, hourly=None):
    warnings = annual.reviewed_warnings(out / "eplusout.err")
    with closing(
        sqlite3.connect((out / "eplusout.sql").as_uri() + "?mode=ro", uri=True)
    ) as con:
        data = summary(con, rooms, banks, b, hourly=hourly)
    data["warnings"] = warnings
    data["status"] = (
        "fail"
        if data["failed"] or data["sensitivity_review"]
        else "review"
        if warnings
        else "pass"
    )
    return data


def run(out, rooms, banks, b, weather, exe):
    if bank_domains.enabled(b["simulation"]):
        return bank_domains.run(out, rooms, banks, b, weather, exe)
    return one(out, rooms, banks, b, weather, exe)


def one(out, rooms, banks, b, weather, exe, *, hourly=None):
    validate(b)
    site = energy.weather(weather, b)
    text = bank_control.model(rooms, banks, b, site)
    done = energy.execute(out, weather, exe, text, expand=False)
    if energy.sha(out / "climate.epw") != b["simulation"]["epw_sha256"]:
        raise ValueError("Changed simulation weather")
    result = review(out, rooms, banks, b, hourly=hourly)
    save(out / "balance.json", result)
    manifest = {
        n: energy.sha(out / n)
        for n in (
            "model.idf",
            "climate.epw",
            "eplusout.sql",
            "eplusout.err",
            "completion.json",
            "balance.json",
        )
    }
    save(
        out / "proof.json",
        dict(
            status=done["status"],
            sha256=manifest,
            version=energy.VERSION,
            engine=energy.sha(exe),
        ),
    )
    return result
