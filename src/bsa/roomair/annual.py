"""Read-only annual meter, coil, comfort and calendar reconciliation."""

from collections import defaultdict
from datetime import date, timedelta
import sqlite3
from contextlib import closing
import json
import numpy as np
from .energy import execute, weather, idf, sha, zone_steps
from .comfort import pmv_ppd
from . import operation, electricity, coil_steps, partition, completion

METERS = [
    "Electricity:Facility",
    "Heating:Electricity",
    "Cooling:Electricity",
    "Fans:Electricity",
    "InteriorLights:Electricity",
    "InteriorEquipment:Electricity",
]


def equal(a, b, why):
    if not np.allclose(a, b, rtol=1e-6, atol=1e-5):
        raise ValueError("Annual mismatch: " + why)


def calendar(con):
    dates = [
        (2025, dt.month, dt.day, h)
        for n in range(365)
        for dt in [date(2025, 1, 1) + timedelta(days=n)]
        for h in range(1, 25)
    ]
    hits = con.execute(
        "SELECT TimeIndex,Year,Month,Day,Hour FROM Time WHERE IntervalType=1 AND Interval=60 AND COALESCE(WarmupFlag,0)=0 ORDER BY TimeIndex"
    ).fetchall()
    if [q[1:] for q in hits] != dates:
        raise ValueError("Incomplete hourly calendar")
    return np.array(hits).T


def series(con):
    columns = {}
    data = defaultdict(list)
    for index, key, name, freq, units in con.execute(
        "SELECT ReportDataDictionaryIndex,KeyValue,Name,ReportingFrequency,Units FROM ReportDataDictionary"
    ):
        tag = (key, name, freq, units)
        if tag in columns:
            raise ValueError("Duplicate meter")
        columns[tag] = index
    skip_steps = (
        " WHERE ReportDataDictionaryIndex NOT IN (SELECT ReportDataDictionaryIndex "
        "FROM ReportDataDictionary WHERE ReportingFrequency='HVAC System Timestep')"
        if any(key[2] == coil_steps.DETAIL for key in columns)
        else ""
    )
    for i, t, v in con.execute(
        "SELECT ReportDataDictionaryIndex,TimeIndex,Value FROM ReportData"
        + skip_steps
        + " ORDER BY TimeIndex"
    ):
        data[i].append((t, v))
    ids, _, month, _, hours = calendar(con)
    period = {
        name: np.array(
            [
                p[0]
                for p in con.execute(
                    "SELECT TimeIndex FROM Time WHERE IntervalType=? ORDER BY TimeIndex",
                    (kind,),
                )
            ]
        )
        for name, kind in [("Monthly", 3), ("Run Period", 4)]
    }
    if len(period["Monthly"]) != 12 or len(period["Run Period"]) != 1:
        raise ValueError("Incomplete annual run")
    period["Hourly"] = ids

    def values(key, name, units="J", freq="Hourly"):
        col = columns[key, name, freq, units]
        t, v = np.asarray(data[col], dtype=float).T
        if not np.array_equal(t, period[freq]) or not np.isfinite(v).all():
            raise ValueError("Incomplete or invalid " + name)
        return v

    return month, hours, values


def comfort(t, mrt, rh, month, awake, s, speed, *, audit=None, trace=None):
    warm = (month >= 5) & (month <= 9)
    pmv = np.full(len(t), np.nan)
    ppd = pmv.copy()
    for include, name in ((warm, "summer_clo"), (~warm, "winter_clo")):
        i = include & awake
        if i.any():
            pmv[i], ppd[i] = pmv_ppd(t[i], mrt[i], speed, rh[i], s["met"], s[name])
    denominator = int(awake.sum())
    if not denominator:
        raise ValueError("No occupied hours")
    valid = awake & np.isfinite(pmv) & np.isfinite(ppd)
    inside = valid & (np.abs(pmv) <= s["pmv_limit"]) & (ppd <= s["ppd_limit"])
    passed = int(inside.sum())
    if trace is not None:
        output, name = trace
        states = np.where(
            ~valid, "?", np.where(inside, "P", np.where(pmv < 0, "C", "W"))
        )
        output[name] = "".join(states[awake].tolist())
    if audit is not None:
        from .comfort_hours import analyse

        output, name, hot, cool = audit
        output[name] = analyse(awake, pmv, ppd, t, mrt, rh, hot, cool, s)
    fraction = passed / denominator
    return dict(
        vr_ms=speed,
        hours=denominator,
        inside_hours=passed,
        unavailable_hours=denominator - int(valid.sum()),
        fraction=fraction,
        pmv_p05_p50_p95=np.percentile(pmv[valid], [5, 50, 95]).tolist()
        if valid.any()
        else None,
        ppd_p95=float(np.percentile(ppd[valid], 95)) if valid.any() else None,
        status="fail"
        if fraction < s["comfort_fraction"]
        else "review"
        if denominator != int(valid.sum())
        else "pass",
    )


def summary(con, rooms, rows, b, *, rating_points=None, detailed=False, emitter=None):
    month, hour, val = series(con)
    s = b["simulation"]
    awake = np.isin(hour, s["awake_hours"])
    on = None
    if "operating_hours" in s:
        on = operation.verify_clock(s, hour, awake, val, equal)
    area = dict(con.execute("SELECT ZoneName,FloorArea FROM Zones"))
    volumes = dict(con.execute("SELECT ZoneName,Volume FROM Zones"))
    if set(area) != {r["key"] for r in rooms}:
        raise ValueError("Wrong zone list")
    sizes = {
        (k, d, u): v
        for k, d, v, u in con.execute(
            "SELECT CompName,Description,Value,Units FROM ComponentSizes"
        )
    }
    hourly = []
    meters = {}
    names = METERS
    if emitter is not None:
        from . import radiant_model, radiant_meter

        if not detailed or on is None or "electricity_basis" not in s:
            raise ValueError("Missing radiant hourly and step accounting")
        names = [*METERS, radiant_model.PUMP]
    for name in names:
        h = val(None, name) / 3600000
        m = val(None, name, freq="Monthly") / 3600000
        annual = val(None, name, freq="Run Period")[0] / 3600000
        equal(m, np.bincount(month, weights=h)[1:], name + " monthly")
        equal(annual, sum(m), name + " total")
        hourly.append(h)
        meters[name] = dict(kwh=float(annual), monthly_kwh=m.tolist())
    equal(hourly[0], np.sum(hourly[1:], axis=0), "end uses")
    for col, power in [(4, "light_w_m2"), (5, "equipment_w_m2")]:
        equal(
            hourly[col],
            np.where(awake, 1, s["gain_fraction_off"])
            * sum(area.values())
            * s[power]
            / 1000,
            power,
        )
    result = {}
    observations = {}
    traces = {}
    start = {}
    fans = 0
    cooling = 0
    fixed = "electricity_basis" in s
    if fixed:
        thermal_heat = np.zeros(len(hour))
        thermal_cool = np.zeros(len(hour))
    for r, t in zip(rooms, rows, strict=True):
        k = r["key"]
        equal(area[k], r["sim_area_m2"], "area " + k)
        equal(volumes[k], r["sim_area_m2"] * r["h"], "volume " + k)
        unit = k + " PTHP"
        heat = unit + " HEATING COIL"
        cool = unit + " COOLING COIL"
        fan = unit + " SUPPLY FAN"
        row = next(q for q in b["devices"] if q[0] == t["indoor"])
        capacity = row[2] if rating_points is None else rating_points[k]["gross_w"]
        if rating_points is not None:
            equal(
                sizes[cool, "User-Specified Gross Rated Sensible Heat Ratio", ""],
                rating_points[k]["gross_shr"],
                k + " gross sensible ratio",
            )
            equal(
                sizes[fan, "Design Electric Power Consumption", "W"],
                rating_points[k]["fan_heat_w"],
                k + " fan heat",
            )
        for part, name, q, u in [
            (heat, "Gross Rated Heating Capacity", row[4], "W"),
            (cool, "Gross Rated Total Cooling Capacity", capacity, "W"),
            (heat, "Rated Air Flow Rate", row[5] / 1000, "m3/s"),
            (cool, "Rated Air Flow Rate", row[5] / 1000, "m3/s"),
            (fan, "Maximum Flow Rate", row[5] / 1000, "m3/s"),
        ]:
            equal(sizes[part, "User-Specified " + name, u], q, k + name)
        equal(
            val(unit + " SUPP HEATING COIL", "Heating Coil Heating Energy"),
            0,
            k + " supplemental heat",
        )
        equal(
            sizes[fan, "Design Electric Power Consumption", "W"],
            (s["fan_internal_pa"] + t.get("balanced_pa", t["external_pa"]))
            * row[5]
            * 0.001
            / s["fan_efficiency"],
            k + " fan",
        )
        fans += val(fan, "Fan Electricity Energy") / 3600000
        cooling += val(cool, "Cooling Coil Electricity Energy") / 3600000
        heating_j = val(heat, "Heating Coil Heating Energy")
        cooling_j = val(cool, "Cooling Coil Total Cooling Energy")
        if "preheat" in b.get("control_study", {}):
            from . import startup

            start[k] = startup.observe(
                hour,
                heating_j,
                cooling_j,
                b["control_study"]["preheat"]["hours_ending"],
            )
        if fixed:
            thermal_heat += heating_j / 3600000
            thermal_cool += cooling_j / 3600000
        temp = val(k, "Zone Mean Air Temperature", "C")
        mrt = val(k, "Zone Mean Radiant Temperature", "C")
        rh = val(k, "Zone Air Relative Humidity", "%")
        times = [
            val(k, "Zone " + n + " Setpoint Not Met Time", "hr")
            for n in ["Heating", "Cooling"]
        ]
        unmet = [float((v if on is None else v[awake]).sum()) for v in times]
        tests = {}
        for test, speed in (("comfort", "vr_ms"), ("sensitivity", "sensitivity_ms")):
            audit = None
            if on is not None:
                audit = (observations.setdefault(k, {}), test, heating_j, cooling_j)
            tests[test] = comfort(
                temp,
                mrt,
                rh,
                month,
                awake,
                s,
                s[speed],
                audit=audit,
                trace=(traces.setdefault(k, {}), test) if on is not None else None,
            )
        result[k] = dict(
            **tests,
            heating_thermal_kwh=float(heating_j.sum() / 3600000),
            cooling_thermal_kwh=float(cooling_j.sum() / 3600000),
            unmet_heating_h=unmet[0],
            unmet_cooling_h=unmet[1],
            unmet_pass=sum(unmet) <= s["unmet_h_limit"],
            awake_air_c=[float(temp[awake].min()), float(temp[awake].max())],
            awake_rh_outside_30_70_h=int((((rh < 30) | (rh > 70)) & awake).sum()),
        )
        if on is not None:
            result[k]["availability"] = operation.verify_room(
                k, on, awake, times, val, equal
            )
        if "room_program" in b:
            from .program import reconcile

            result[k]["program"], ventilation = reconcile(
                r, b, awake, val, equal, operating=on
            )
            fans += ventilation
        if "control_study" in b or on is not None or s.get("verify_setpoints"):
            from . import preheat, setpoints

            result[k]["heat_c"] = setpoints.heating(r, b)
            if s.get("verify_setpoints"):
                result[k]["cool_c"] = setpoints.cooling(r, b)
                result[k]["energyplus_m2"] = area[k]
            if k in b.get("_preheat", {}):
                result[k]["preheat"] = dict(
                    period=preheat.period(b), heat_c=b["_preheat"][k]
                )
            for mode, value in (
                ("Heating", preheat.temperatures(b, k, hour, setpoints.heating(r, b))),
                ("Cooling", setpoints.cooling(r, b)),
            ):
                equal(
                    val(k, "Zone Thermostat " + mode + " Setpoint Temperature", "C"),
                    value,
                    k + " " + mode + " control",
                )
    intake = {}
    if "_intake" in b:
        from .intake.measure import review

        intake["outdoor_air"], mechanical = review(con, b, result, val)
        fans += mechanical
    equal(fans, hourly[3], "fan energy")
    equal(cooling, hourly[2], "coil cooling energy")
    steps = {}
    if detailed:
        clock = coil_steps.clock(con, calendar(con)[0])
        steps = coil_steps.trace(con, result, clock, val)
        if any(q["year_mixed_h"] != len(steps[k]["hours"]) for k, q in start.items()):
            raise ValueError("Detailed HVAC activity differs from startup evidence")
    radiant = {}
    if emitter is not None:
        source, radiant["radiant"] = radiant_meter.measure(
            con, emitter, val, hourly[6], on, sizes, clock, equal, occupied=awake
        )
        thermal_heat += source
    basis = {}
    if fixed:
        hourly, meters, basis = electricity.estimate(
            s, month, thermal_heat, thermal_cool, meters, hourly, names=names
        )
    return dict(
        meters=meters,
        **radiant,
        **intake,
        **basis,
        **(dict(startup=start) if start else {}),
        **(dict(coil_steps=steps) if detailed else {}),
        **(
            {
                "operation": operation.record(s, awake, on, hourly),
                "comfort_hours": observations,
                "occupied_states": traces,
            }
            if on is not None
            else {}
        ),
        zones=result,
        area_m2=sum(area.values()),
        volumes_m3=volumes,
        hours=len(hour),
        peak_hour_kw=float(hourly[0].max()),
        hvac_kwh=float(np.sum(hourly[1:4]))
        + (float(hourly[6].sum()) if emitter is not None else 0),
        total_kwh=float(hourly[0].sum()),
        eui_kwh_m2=float(hourly[0].sum() / sum(area.values())),
    )


def reviewed_warnings(path):
    warnings = [
        line.strip()
        for line in path.read_text(errors="replace").splitlines()
        if "Warning **" in line
    ]
    if any("not fully enclosed" in line.lower() for line in warnings):
        raise ValueError("Thermal zone not fully enclosed. Inspect " + str(path))
    return warnings


def replay_base(
    root,
    rooms,
    rows,
    b,
    report,
    *,
    mode="base",
    cooling=None,
    ground=None,
    partitions=None,
):
    """Rebuild one scenario from its brief and reconcile its original hourly database."""
    from bsa import workspace

    base = report[mode]
    s = b["simulation"]
    if mode not in (
        "base",
        "alternative",
        "reference",
        "initial",
        "near_rating",
        "ground",
        "partition",
    ) or (mode == "ground") != (ground is not None):
        raise ValueError("Unknown annual replay case")
    if (mode == "partition") != (partitions is not None):
        raise ValueError("Check partition replay inputs")
    if mode == "reference":
        b = dict(
            b,
            loads=dict(b["loads"], heat_c=s["reference_heat_c"]),
            _room_heat_c={},
            _preheat={},
        )
    shgc = s["variant_shgc"] if mode == "alternative" else s["shgc"]
    if (
        mode in ("initial", "reference", "alternative")
        and base["solar_targets"]
        or base.get("electricity_basis") != s.get("electricity_basis")
        or "heat_c" in base
        and base["heat_c"] != b["loads"]["heat_c"]
        or "shgc" in base
        and base["shgc"] != shgc
        or "control_study" in b
        and base.get("room_heat_c") != b.get("_room_heat_c", {})
    ):
        raise ValueError("Unexpected annual replay settings for " + mode)
    folder = root / mode
    epw, template, model, sql = [
        folder / name for name in ("climate.epw", "in.idf", "model.idf", "eplusout.sql")
    ]
    files = [epw, template, model, sql]
    if not all(
        path.resolve().is_relative_to(root.resolve())
        and workspace.allowed(path)
        and path.is_file()
        for path in files
    ):
        raise ValueError("Missing annual replay evidence")
    expected = [
        report["weather_sha256"],
        sha(template),
        base["idf_sha256"],
        base["sql_sha256"],
    ]
    if [sha(v) for v in files] != expected:
        raise ValueError("Changed annual replay evidence")
    if "_intake" in b:
        from .intake.audit import check_idf

        check_idf(model, b, rooms)
    diagnostics = completion.replay(folder, base, reviewed_warnings)
    extra = {"cooling": cooling} if cooling is not None else {}
    if ground is not None:
        if base["solar_targets"] != report["base"]["solar_targets"]:
            raise ValueError("Changed ground glazing")
        extra["ground"] = ground
    if "zone_timesteps_per_hour" in base:
        if base["zone_timesteps_per_hour"] != zone_steps(b):
            raise ValueError("Changed zone timestep")
    elif "zone_timesteps_per_hour" not in b["simulation"]:
        # Legacy BSA wrote four steps per hour regardless of the IFC scope.
        b = dict(b, simulation=dict(b["simulation"], zone_timesteps_per_hour=4))
    design = idf(
        rooms,
        rows,
        b,
        weather(epw, b),
        shgc,
        base["solar_targets"],
        **extra,
    )
    if partitions is not None:
        design = partition.apply(design, partitions)
    if "coil_steps" in base:
        if not coil_steps.enabled(b, mode):
            raise ValueError("Unexpected detailed HVAC run")
        design += coil_steps.requests(rooms)
    if template.read_text(encoding="ascii") != design:
        raise ValueError("Primary simulation input disagrees with installation")
    with closing(sqlite3.connect(sql.resolve().as_uri() + "?mode=ro", uri=True)) as con:
        args = {"rating_points": cooling} if cooling is not None else {}
        if "coil_steps" in base:
            args["detailed"] = True
        actual = summary(con, rooms, rows, b, **args)
        if partitions is not None:
            partition.verify_sql(con, partitions)
        if ground is not None:
            from . import slab

            actual["floor_readings"] = slab.readings(con, ground, b)
    if "occupied_states" not in base:
        actual.pop("occupied_states", None)
    if "comfort_hours" not in base and "preheat" not in b.get("control_study", {}):
        # Earlier scheduled packages kept comfort counts without the hourly breakdown.
        actual.pop("comfort_hours", None)
    if "startup" not in base and "refine_step_c" not in b.get("control_study", {}).get(
        "preheat", {}
    ):
        # Retain read access to preheat evidence issued before the coil comparison.
        actual.pop("startup", None)
    if any(base.get(k) != v for k, v in actual.items()):
        raise ValueError("Primary simulation summary disagrees with SQL")
    if [sha(v) for v in files] != expected or any(
        sha(path) != original for path, original in diagnostics.items()
    ):
        raise ValueError("Annual evidence changed during review")


def replay_comparisons(root, rooms, rows, b, report):
    """Keep reference and glazing comparisons bound to the same physical installation."""
    modes = ["alternative", "reference"]
    if "initial" in report:
        modes.append("initial")
    for mode in modes:
        if mode not in report:
            raise ValueError("Missing annual comparison " + mode)
        replay_base(root, rooms, rows, b, report, mode=mode)
    baseline = report.get("initial", report["base"])
    if (
        report["control_change_kwh"]
        != baseline["total_kwh"] - report["reference"]["total_kwh"]
        or report["change_kwh"]
        != report["alternative"]["total_kwh"] - report["base"]["total_kwh"]
    ):
        raise ValueError("Stale electrical comparison")


def annual(
    root,
    rooms,
    rows,
    b,
    epw,
    exe,
    targets=(),
    *,
    screen=False,
    ground=None,
    partitions=None,
):
    from .refinement import compare
    from bsa.split_system import rating

    s = b["simulation"]
    site = weather(epw, b)
    report = {}
    extra = []
    if b.get("split"):
        report["cooling_basis"] = rating.estimate(rows, b)
        if report["cooling_basis"]["rooms"]:
            extra.append(("near_rating", s["shgc"]))
    isolated_refinement = targets and "control_study" not in b
    scenarios = [
        ("base", s["shgc"]),
        ("alternative", s["variant_shgc"]),
        ("reference", s["shgc"]),
        *([("initial", s["shgc"])] if isolated_refinement else []),
        *extra,
    ]
    if screen:
        scenarios = [s for s in scenarios if s[0] in ("base", "near_rating")]
    elif ground is not None:
        scenarios.append(("ground", s["shgc"]))
    if not screen and partitions is not None:
        scenarios.append(("partition", s["shgc"]))

    def simulate(scenario):
        name, shgc = scenario
        controls = (
            list(targets)
            if name in ("base", "near_rating", "ground", "partition")
            else []
        )
        cooling = report["cooling_basis"]["rooms"] if name == "near_rating" else None
        settings = (
            dict(
                b,
                loads=dict(b["loads"], heat_c=s["reference_heat_c"]),
                _room_heat_c={},
                _preheat={},
            )
            if name == "reference"
            else b
        )
        out = root / name
        kwargs = {"ground": ground} if name == "ground" else {}
        text = idf(
            rooms, rows, settings, site, shgc, controls, cooling=cooling, **kwargs
        )
        if name == "partition":
            text = partition.apply(text, partitions)
        detailed = coil_steps.enabled(settings, name)
        if detailed:
            text += coil_steps.requests(rooms)
        done = execute(out, epw, exe, text)
        if "_intake" in settings:
            from .intake.audit import check_idf

            check_idf(out / "model.idf", settings, rooms)
        sql = out / "eplusout.sql"
        if sha(out / "climate.epw") != s["epw_sha256"]:
            raise ValueError("Changed weather")
        with closing(
            sqlite3.connect(sql.resolve().as_uri() + "?mode=ro", uri=True)
        ) as c:
            result = summary(
                c, rooms, rows, settings, rating_points=cooling, detailed=detailed
            )
            if name == "partition":
                partition.verify_sql(c, partitions)
            if name == "ground":
                from . import slab

                result["floor_readings"] = slab.readings(c, ground, b)
            windows = c.execute(
                "SELECT s.SurfaceName,c.Name FROM Surfaces s JOIN Constructions c USING(ConstructionIndex) WHERE s.ClassName='Window'"
            ).fetchall()
            expected = {
                r["key"] + "W" + str(i) + "G": (
                    "SOLARTARGET" if r["key"] in controls else "WINDOW"
                )
                for r in rooms
                for i, e in enumerate(r["edges"])
                if e["glass"] > 1e-7
            }
            if dict(windows) != expected:
                raise ValueError("SQL window assignment mismatch")
        if sha(sql) != done["artifacts"][sql.name]:
            raise ValueError("Changed SQL")
        result.update(
            zone_timesteps_per_hour=zone_steps(settings),
            heat_c=settings["loads"]["heat_c"],
            shgc=shgc,
            solar_targets=controls,
            windows=dict(windows),
            completion=done["status"],
            warnings=reviewed_warnings(out / "eplusout.err"),
            idf_sha256=sha(out / "model.idf"),
            sql_sha256=sha(sql),
        )
        if "control_study" in b:
            result["room_heat_c"] = settings.get("_room_heat_c", {})
        return name, result

    if zone_steps(b) > 4 and len(scenarios) > 1:
        from concurrent.futures import ThreadPoolExecutor

        # Each engine owns its model, process, SQL and working directory.
        with ThreadPoolExecutor(max_workers=2) as pool:
            report.update(pool.map(simulate, scenarios))
    else:
        report.update(map(simulate, scenarios))
    if screen:
        report.update(weather_sha256=s["epw_sha256"], construction_approved=False)
        (root / "annual.json").write_text(json.dumps(report, indent=2, allow_nan=False))
        return report
    report.update(
        control_change_kwh=report["initial" if isolated_refinement else "base"][
            "total_kwh"
        ]
        - report["reference"]["total_kwh"],
        change_kwh=report["alternative"]["total_kwh"] - report["base"]["total_kwh"],
        weather_sha256=s["epw_sha256"],
        construction_approved=False,
    )
    if isolated_refinement:
        report["refinement"] = compare(report)
    if "cooling_basis" in report:
        rating.finish(root, report)
    (root / "annual.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    return report
