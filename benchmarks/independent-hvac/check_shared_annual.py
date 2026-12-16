"""Independent review of the KIT annual pair. No BSA design or simulation imports."""

from contextlib import closing
from datetime import datetime, timedelta
from importlib.metadata import version
import math
import sqlite3

import numpy as np

from check_program import read, require, sha


def close(x, y, tol=0.0001):
    return np.allclose(x, y, atol=tol, rtol=0)


def profiles(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        periods = db.execute(
            "SELECT TimeIndex,Year,Month,Day,Hour FROM Time WHERE Interval=60 AND IntervalType=1 AND COALESCE(WarmupFlag,0)=0 ORDER BY TimeIndex"
        ).fetchall()
        require(len(periods) == 8760, "hour count")
        for i, (_, year, month, day, hour) in enumerate(periods):
            date = datetime(2025, 1, 1) + timedelta(hours=i)
            require(
                (date.year, date.month, date.day, date.hour + 1)
                == (year, month, day, hour),
                "weather calendar",
            )
        mapping = {it[0]: i for i, it in enumerate(periods)}
        columns = {
            idx: (key, n)
            for idx, key, n in db.execute(
                "SELECT ReportDataDictionaryIndex,KeyValue,Name FROM ReportDataDictionary where ReportingFrequency='Hourly'"
            )
        }
        require(len(set(columns.values())) == len(columns), "duplicate time series")
        data = {k: np.full(8760, np.nan) for k in columns}
        for index, dt, v in db.execute(
            "SELECT ReportDataDictionaryIndex,TimeIndex,Value FROM ReportData"
        ):
            if index in data:
                data[index][mapping[dt]] = v
        require(
            all(np.isfinite(v).all() for v in data.values()),
            "missing simulation sample",
        )
        return {columns[k]: q for k, q in data.items()}, np.array(periods).T


def calculate(
    out,
    plan,
    *,
    hourly=None,
    resistance_reheat=False,
    ventilation_w=None,
    dispatch=None,
):
    from pythermalcomfort.models import pmv_ppd_iso

    proof = read(out / "proof.json")
    for name in [
        "balance.json",
        "model.idf",
        "climate.epw",
        "eplusout.sql",
        "eplusout.err",
        "completion.json",
    ]:
        require(sha(out / name) == proof["sha256"][name], "annual identity " + name)
    require(
        proof["sha256"]["climate.epw"]
        == "da3080bece54c41ab3021ed09eba7e268064bcbae64203a0f8ac81ca7ae340ec",
        "EPW identity",
    )
    require(
        "0 Warning; 0 Severe Errors" in (out / "eplusout.err").read_text(),
        "engine warnings",
    )
    model = (out / "model.idf").read_text()
    require(
        "ZoneVentilation:" not in model
        and all(
            f"Schedule:Constant,{name},Any,{t}" in model
            for name, t in (("Heat", 23), ("Cool", 24))
        ),
        "external air and setpoints",
    )
    report = read(out / "balance.json")
    v, (_, _, month, _, hour) = profiles(out / "eplusout.sql")
    if dispatch is not None:
        dispatch.update({name: data for (key, name), data in v.items() if key == "EMS"})
    use = (hour >= 9) & (hour <= 17)
    on = (hour >= 6) & (hour <= 18)
    clo = np.where((month >= 5) & (month <= 9), 0.6, 1.0)
    stats = {}
    electricity = np.zeros(8760)
    if ventilation_w is not None:
        electricity += on * ventilation_w / 1000
        require(
            abs(float(electricity.sum()) - report["separate_fans_kwh"]) < 1e-6,
            "separate fan electricity",
        )
    else:
        require("separate_fans_kwh" not in report, "unexpected fan electricity")
    faults = []
    for bank in plan["banks"]:
        key = "AH" + bank["tag"]

        def value(n):
            return v["EMS", key + " " + n]

        if np.max(value("Overflow") + value("StateHold")) > 0:
            faults.append(key)
        fans = np.array(bank["performance"]["plant"]["fan_electric_kw"])
        require(
            close(
                value("Heating")
                + value("Reheat")
                - value("Cooling")
                + 1000 * on * fans[0],
                value("Delta"),
            ),
            key + " energy",
        )
        electricity += (
            on * fans.sum()
            + (
                value("Cooling") / 3
                + value("Heating") / 2.75
                + value("Reheat") / (1 if resistance_reheat else 2.75)
                + value("Branch")
            )
            / 1000
        )
        local = np.zeros(8760)
        for k, row in bank["rooms"].items():
            zone = report["zones"][k]
            inlet = k + "INLET"
            mass = v[inlet, "System Node Mass Flow Rate"]
            people = zone["people"]
            for suffix, n, gain in (
                ("SENSIBLE", "Convective Heating", 70),
                ("LATENT", "Latent Gain", 45),
            ):
                require(
                    close(
                        v[k + suffix, "Other Equipment " + n + " Energy"] / 3600,
                        use * people * gain,
                    ),
                    "gains " + k,
                )
            require(
                close(mass, on * 1.2 * row["flow_lps"] / 1000, 1e-6), "supply mass " + k
            )
            require(
                close(
                    v[inlet, "System Node Humidity Ratio"][on],
                    value("Humidity")[on],
                    1e-7,
                ),
                "supply moisture",
            )
            delta = v[inlet, "System Node Temperature"][on] - value("Supply")[on]
            heaters = [
                n
                for n in bank["network"]["nodes"].values()
                if n["kind"] == "heater" and n["room"] == k
            ]
            require(
                zone["trim_w"] == len(heaters) * 500
                and len(heaters) in (0, row["count"]),
                "installed " + k,
            )
            if heaters:
                duty = value(k)
                require(
                    duty.max() <= len(heaters) * 500.0001
                    and close(duty.sum() / 1000, zone["trim_kwh"]),
                    "electric schedule",
                )
                require(
                    np.all(duty[on] >= 1006 * mass[on] * delta - 0.001)
                    and np.all(duty[on] <= 1025 * mass[on] * delta + 0.001),
                    "trim heat",
                )
                local += duty
            else:
                require(close(delta, 0), "discharge " + k)
            t = v[k, "Zone Mean Air Temperature"]
            mrt = v[k, "Zone Mean Radiant Temperature"]
            rh = v[k, "Zone Air Relative Humidity"]
            counts = []
            for speed, name in ((0.1, "comfort"), (0.2, "sensitivity")):
                pc = pmv_ppd_iso(
                    tdb=t[use],
                    tr=mrt[use],
                    vr=speed,
                    rh=rh[use],
                    met=1.1,
                    clo=clo[use],
                    round_output=False,
                    limit_inputs=True,
                )
                count = int(((abs(pc.pmv) <= 0.5) & (pc.ppd <= 10)).sum())
                ref = zone[name]
                require(
                    count == ref["inside_hours"]
                    and ref["hours"] == 3285
                    and close(count / 3285, ref["fraction"], 1e-8),
                    "comfort " + k,
                )
                counts.append(count)
            low, high = [
                sum(v[k, "Zone " + mode + " Setpoint Not Met Time"][use])
                for mode in ("Heating", "Cooling")
            ]
            require(
                close([low, high], [zone["heat_unmet_h"], zone["cool_unmet_h"]]),
                "unmet " + k,
            )
            if min(counts) < 2628 or low + high > 120:
                faults.append(k)
            stats[k] = [float(low + high), *counts]
        require(close(local, value("Branch")), "local loads " + key)
    require(close(electricity.sum(), report["hvac_kwh"]), "HVAC kWh")
    require(
        close(np.bincount(month, weights=electricity)[1:], report["hvac_by_month_kwh"]),
        "HVAC monthly",
    )
    require(bool(faults) == (report["status"] != "pass"), "annual decision")
    if hourly is not None:
        hourly.update(
            hour=list(range(1, 8761)),
            hvac_electric_kwh=electricity.tolist(),
            zones={
                k: dict(
                    db_c=v[k, "Zone Mean Air Temperature"].tolist(),
                    mrt_c=v[k, "Zone Mean Radiant Temperature"].tolist(),
                    rh_pct=v[k, "Zone Air Relative Humidity"].tolist(),
                    heat_unmet_h=v[k, "Zone Heating Setpoint Not Met Time"].tolist(),
                    cool_unmet_h=v[k, "Zone Cooling Setpoint Not Met Time"].tolist(),
                )
                for k in stats
            },
        )
    return dict(
        failed=sorted(faults),
        worst_unmet_h=max(q[0] for q in stats.values()),
        min_hours=[min(q[i] for q in stats.values()) for i in (1, 2)],
        hvac_kwh=round(float(electricity.sum()), 3),
    )


def audit(d, issue, report, plans, register, raw, cellrow, text):
    record = read(d / "study/comparison.json")
    require(
        "M-601" in plans
        and report["comparison"] == record
        and issue["comparison_sha256"] == sha(d / "study/comparison.json"),
        "annual source",
    )
    require(
        issue["annual_proof"] == sha(d / "annual/proof.json")
        and report["annual"] == read(d / "annual/balance.json"),
        "reported balances",
    )
    results = {}
    for k, v in record["attempts"].items():
        if v["status"] == "infeasible":
            require(bool(v.get("cause")), "missing rejection")
            continue
        proposal = d / "study" / (k + ".json")
        require(sha(proposal) == v["proposal"], "trial identity")
        plan = read(proposal)
        require(
            {
                zone: setting
                for unit in plan["banks"]
                for zone, setting in unit.get("trim_target", {}).items()
            }
            == v["trim_target"],
            "trial controller identity " + k,
        )
        q = calculate(d / "study" / k, plan)
        require(
            close(q["hvac_kwh"], v["electric_kwh"], 0.001)
            and (not q["failed"]) == (v["status"] == "pass"),
            "trial decision",
        )
        results[k] = q
    valid = [k for k, v in results.items() if not v["failed"]]
    chosen = min(valid, key=lambda k: results[k]["hvac_kwh"])
    require(
        chosen == record["selected"] == issue["selected"]
        and read(d / "plan.json") == read(d / "study" / (chosen + ".json")),
        "selection",
    )
    checked = calculate(d / "annual", report)
    require(
        not checked["failed"]
        and close(checked["hvac_kwh"], results[chosen]["hvac_kwh"], 0.1),
        "reopened state",
    )
    full = " ".join(text.split())
    require("%.1f kWh" % report["annual"]["hvac_kwh"] in full, "published electricity")
    heaters = set()
    for num, r in register.items():
        z = "Z" + r["marks"][0][:-1]
        a = report["annual"]["zones"][z]
        tags = []
        for mark in r["marks"]:
            ht = "HT" + mark
            if ht not in raw:
                continue
            n = raw[ht]
            require(
                n["category"] == "Duct Accessories"
                and n["selection"] == "Electric 500 W / 8 Pa"
                and len(n["ports"]) == 2,
                "heater " + ht,
            )
            require(
                close(math.dist(*[p["xyz"] for p in n["ports"]]), 0.3),
                "heater envelope",
            )
            require(sum(t == ht for _, _, t in plans["M-101"]) == 1, "heater label")
            duct = raw["BS" + mark]
            v = duct["q"] / 3600 / (math.pi * (duct["mm"] / 2000) ** 2)
            require(
                v >= 1.5 and min(duct["m"], raw["US" + mark]["m"]) >= duct["mm"] / 1000,
                "heater straight and velocity",
            )
            cellrow(
                "M-601",
                ht,
                0,
                [0, 60, 119, 178, 218, 256, 303, 356],
                [
                    ht,
                    num,
                    "S" + mark,
                    "500",
                    "8",
                    "%g" % duct["mm"],
                    "%.0f" % duct["q"],
                    "%.2f" % v,
                ],
            )
            tags.append(ht)
            heaters.add(ht)
        require(
            close(r["flow_lps"], a["supply_lps"])
            and r["people"] == a["people"]
            and 500 * len(tags) == a["trim_w"],
            "room trim " + z,
        )
        cells = [
            num,
            z,
            "AH" + r["bank"],
            str(r["people"]),
            str(len(r["marks"])),
            "%.1f" % (r["flow_lps"] * 3.6),
            "%.1f" % (a["min_on_lps"] * 3.6),
            " ".join(tags) or "-",
            "%.0f" % a["trim_w"],
            "%.1f" % a["trim_kwh"],
            "%.2f" % a["unmet_h"],
            "%.1f%%" % (a["comfort"]["fraction"] * 100),
            "%.1f%%" % (a["sensitivity"]["fraction"] * 100),
        ]
        cellrow(
            "M-601",
            z,
            1,
            [0, 54, 107, 173, 223, 265, 338, 402, 508, 570, 633, 689, 750],
            cells,
        )
        row = [
            num,
            z,
            a["unit"],
            "%.2f" % a["min_on_lps"],
            *["%.2f" % t for t in a["occupied_c"]],
            "%.2f" % a["heat_unmet_h"],
            "%.2f" % a["cool_unmet_h"],
            cells[-2],
            cells[-1],
            cells[-4],
        ]
        require(" ".join(row) in full, "annual PDF room " + z)
    require(
        heaters == {k for k, v in raw.items() if v["category"] == "Duct Accessories"},
        "physical heater count",
    )
    return dict(
        checker=version("pythermalcomfort"),
        selected=chosen,
        trials=results,
        readback=checked,
        heaters=sorted(heaters),
    )
