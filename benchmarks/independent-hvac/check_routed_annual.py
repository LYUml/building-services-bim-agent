"""Read-only comparison of native equipment, DWG schedules and EnergyPlus runs."""

from contextlib import closing
import sqlite3
import numpy as np
from parity import read, require, sha
from check_room_outdoor import peak_coils
from check_shared_annual import profiles, close


def comfort(v, key, cfg, month, awake, on, reported):
    from pythermalcomfort.models import pmv_ppd_iso

    db, mrt, rh = (
        v[key, "Zone " + name][awake]
        for name in (
            "Mean Air Temperature",
            "Mean Radiant Temperature",
            "Air Relative Humidity",
        )
    )
    for r, name in ((db, "occupied_c"), (mrt, "radiant_c"), (rh, "occupied_rh")):
        require(close([r.min(), r.max()], reported[name]), "Occupied range " + key)
    summer = (month[awake] >= 5) & (month[awake] <= 9)
    failures = []
    for name, col in (("comfort", "vr_ms"), ("sensitivity", "sensitivity_ms")):
        ans = pmv_ppd_iso(
            tdb=db,
            tr=mrt,
            vr=cfg[col],
            rh=rh,
            met=cfg["met"],
            clo=np.where(summer, cfg["summer_clo"], cfg["winter_clo"]),
            round_output=False,
            limit_inputs=True,
        )
        # BSA also excludes values above the documented partial pressure range.
        valid = (
            np.isfinite(ans.pmv)
            & np.isfinite(ans.ppd)
            & (10 * rh * np.exp(16.6536 - 4030.183 / (db + 235)) <= 2700)
        )
        count = int(
            np.sum(
                valid
                & (np.abs(ans.pmv) <= cfg["pmv_limit"])
                & (ans.ppd <= cfg["ppd_limit"])
            )
        )
        row = reported[name]
        status = (
            "fail"
            if count / len(db) < cfg["comfort_fraction"]
            else "pass"
            if valid.all()
            else "review"
        )
        require(
            row["hours"] == len(db)
            and row["vr_ms"] == cfg[col]
            and count == row["inside_hours"]
            and int(np.sum(~valid)) == row["unavailable_hours"]
            and row["status"] == status
            and close(row["fraction"], count / len(db), 1e-9),
            "Thermal comfort " + key + " " + name,
        )
        if status != "pass":
            failures.append(name)
    heat, cool = (
        v[key, "Zone " + name + " Setpoint Not Met Time"][awake].sum()
        for name in ("Heating", "Cooling")
    )
    require(
        close(
            [heat, cool, heat + cool],
            [reported["heat_unmet_h"], reported["cool_unmet_h"], reported["unmet_h"]],
        ),
        "Unmet hours " + key,
    )
    if heat + cool > cfg["unmet_h_limit"]:
        failures.append("heating" if heat > cool else "cooling")
    if "humidity" in cfg:
        h = cfg["humidity"]
        n = int(np.count_nonzero(rh > h["maximum_rh"]))
        require(
            reported["humidity"]
            == dict(
                limit=h["maximum_rh"],
                allowance_h=h["allowance_h"],
                hours=n,
                exceeded=n > h["allowance_h"],
            ),
            "Excess humidity " + key,
        )
        if n > h["allowance_h"]:
            failures.append("humidity")
    for name, stream in reported["units"].items():
        if name == "Exhaust":
            continue
        limited = v["EMS", key + " " + name + "Limited"]
        hours = limited[awake].sum()
        require(
            limited.min() >= 0
            and limited.max() <= 1.0000001
            and not np.any(limited[~on])
            and close(limited.sum(), stream["limited_h"])
            and close(hours, stream["occupied_limited_h"]),
            "Equipment target hours " + stream["tag"],
        )
        if (
            name == "Outside"
            and "intake_coils" in cfg
            and hours > cfg["intake_coils"]["allowance_h"] + 1e-7
        ):
            failures.append("intake")
    require(sorted(failures) == sorted(reported["issues"]), "Thermal flags " + key)


def plant(row, ref, case, cfg, fans, devices, v, on, peaks):
    tag = row["tag"]
    fan = fans[row["fan"]]
    q = fan["volume_m3h"]
    power = fan[cfg["filter"]]["electric_w"]
    ports = [p for p in devices[tag]["connectors"] if p["domain"] == "DomainHvac"]
    require(
        sorted(p["direction"] for p in ports) == ["In", "Out"]
        and all(abs(p["flow_m3h"] - q) < 0.001 for p in ports)
        and close(row["m3h"], q)
        and close(row["fan_w"], power)
        and close(row["fan_kwh"], power * on.sum() / 1000, 0.001),
        "Physical duty " + tag,
    )
    electric = power * on
    if case.endswith("Exhaust"):
        return electric
    loads = {}
    for name in ("Latent", "Sensible", "Cooling", "Heating"):
        w = loads[name] = v["EMS", case + name]
        maximum = peaks[case + name]
        field = name.lower() + "_w"
        require(
            0 <= w.min()
            and not np.any(w[~on])
            and w.max() - 1e-5 <= maximum <= ref[field] + 1e-5
            and close(maximum, row["peak"][field])
            and close(row[field], ref[field])
            and close(w.sum() / 1000, row["thermal_kwh"][name]),
            "Coil rating " + tag + " " + name,
        )
    require(
        close(loads["Cooling"], loads["Latent"] + loads["Sensible"]),
        "Wet coil energy " + tag,
    )
    return (
        electric
        + loads["Cooling"] / cfg["base_cooling_cop"]
        + loads["Heating"] / cfg["base_heating_cop"]
    )


def run(root, entry, spec, issued, targets, fans, elements, fields, source, drains):
    import check_routed_condensate

    cfg = spec["simulation"]
    for name in (
        "model.idf",
        "climate.epw",
        "completion.json",
        "eplusout.err",
        "eplusout.sql",
        "balance.json",
        "hvac.csv",
    ):
        require(sha(root / name) == entry["files"][name], "Annual artifact " + name)
    res = read(root / "balance.json")
    completion = read(root / "completion.json")
    require(
        res == entry["result"]
        and not res["field_verified"]
        and not res["design_accepted"]
        and entry["files"]["climate.epw"] == cfg["epw_sha256"]
        and completion["completion_verified"]
        and completion["engine_sha256"] == entry["engine"]
        and "0 Warning; 0 Severe Errors" in (root / "eplusout.err").read_text()
        and not res["warnings"],
        "Simulation scope or engine warnings",
    )
    v, (_, _, month, _, hour) = profiles(root / "eplusout.sql")
    on = np.isin(hour, cfg["operating_hours"])
    awake = np.isin(hour, cfg["awake_hours"])
    model = (root / "model.idf").read_text()
    require(
        res["rooms"].keys() == issued.keys()
        and res["hours"] == 8760
        and res["occupied_h"] == int(awake.sum())
        and res["on_h"] == int(on.sum())
        and "ZoneVentilation:" not in model
        and all(
            f"Schedule:Constant,{name},Any,{spec['thermal'][name.lower() + '_c']}"
            in model
            for name in ("Cool", "Heat")
        ),
        "Annual room set and operating schedule",
    )
    power = np.zeros(len(hour))
    with closing(
        sqlite3.connect((root / "eplusout.sql").as_uri() + "?mode=ro", uri=True)
    ) as con:
        check_routed_condensate.verify(res, con, v, on, model, source, drains, fields)
        peaks = dict(
            con.execute("""SELECT d.Name,x.MaxValue FROM ReportExtendedData x JOIN ReportData r USING(ReportDataIndex)
           JOIN ReportDataDictionary d USING(ReportDataDictionaryIndex)
           WHERE d.KeyValue='EMS' AND d.ReportingFrequency='Run Period' AND d.Units='W'""")
        )
    for i, (k, r) in enumerate(sorted(issued.items()), 1):
        zone = f"Z{i:04d}"
        z = res["rooms"][k]
        t = targets[r["unit"]]
        (code,) = [
            line
            for line in model.splitlines()
            if line.startswith("EnergyManagementSystem:Program," + zone + "Control,")
        ]
        require(
            z["zone"] == zone
            and z["targets"] == t
            and [float(f[11:]) for f in code.split(",") if f.startswith("SET SetT = ")]
            == [t["summer"], t["winter"]],
            "Seasonal dispatch " + k,
        )
        values = z["units"]
        (rating,) = [dict(u) for u in spec["units"] if u["selection"] == r["selection"]]
        if k in spec.get("plant", {}):
            for name in ("heating_w", "cooling_w"):
                rating[name] = min(rating[name], spec["plant"][k][name])
        machines = {"Local": (r["unit"], r["fan"]["mark"], rating)}
        program = code.split(f"SET Tin = T{zone},")[-1]
        require(
            program != code
            and f"SET Heating = @Min Need {rating['heating_w']:.8f}," in program
            and f"IF (Dry > {rating['sensible_w']:.8f}) || (Wet > {rating['latent_w']:.8f}) || (Total > {rating['cooling_w']:.8f})"
            in program,
            "Local pair limits in EnergyPlus " + k,
        )
        if k in spec.get("ventilation", {}).get("rooms", []):
            for stream, name in (("Outside", "intake"), ("Exhaust", "extract")):
                item = r["ventilation"][name]
                reference = dict(spec["ventilation"][name])
                if stream == "Outside" and "intake_coils" in cfg:
                    require(
                        t["intake"] == item["unit"]
                        and values[stream]["coil"] == t["coil"],
                        "Intake reference " + k,
                    )
                    if t["coil"] != "Base":
                        (option,) = [
                            a
                            for a in cfg["intake_coils"]["options"]
                            if a["code"] == t["coil"]
                        ]
                        for field in (
                            "sensible_w",
                            "latent_w",
                            "cooling_w",
                            "heating_w",
                        ):
                            require(
                                option[field] >= reference[field], "Reduced rating " + k
                            )
                            reference[field] = option[field]
                    require(
                        f"IF (Dry > {reference['sensible_w']:.8f}) || (Wet > {reference['latent_w']:.8f}) || (Total > {reference['cooling_w']:.8f})"
                        in code
                        and f"SET Heating = @Min Need {reference['heating_w']:.8f}"
                        in code,
                        "Intake limits in EnergyPlus " + k,
                    )
                machines[stream] = (
                    item["unit"],
                    item["fan"],
                    reference,
                )
        require(machines.keys() == values.keys(), "HVAC streams " + k)
        local = np.zeros(len(hour))
        for stream, (tag, fan, ref) in machines.items():
            row = values[stream]
            require(
                row["tag"] == tag
                and row["fan"] == fan
                and row["selection"] == ref["selection"],
                "Stream origin " + k,
            )
            local += (
                plant(row, ref, zone + " " + stream, cfg, fans, elements, v, on, peaks)
                / 1000
            )
        if "dry_rh" in t:
            local += v["EMS", zone + " LocalReheat"] / 1000
        power += local
        outdoor = values.get("Outside", {}).get("m3h", 0)
        mass = (values["Local"]["m3h"] + outdoor) * spec["limits"]["rho"] / 3600
        require(
            close(v[zone + "INLET", "System Node Mass Flow Rate"], mass * on, 1e-8)
            and close(z["modelled_outdoor_lps"], outdoor / 3.6)
            and close(z["hvac_kwh"], local.sum(), 0.001)
            and close(z["peak_kw"], local.max()),
            "Unit electricity or delivered mass " + k,
        )
        key = zone + " LocalReheat"
        dev = values["Local"]
        if "dry_rh" in t:
            heater = cfg["humidity"]["integrated_w"][r["selection"]]
            trace = v["EMS", key]
            require(
                heater == dev["reheat_w"]
                and heater > 0
                and 0 < t["dry_rh"] < cfg["humidity"]["maximum_rh"]
                and close(peaks[key], dev["peak"]["reheat_w"])
                and 0
                <= trace.min()
                <= trace.max()
                <= peaks[key] + 1e-5
                <= heater + 2e-5
                and not np.any(trace[~on])
                and close(trace.sum() / 1000, dev["reheat_kwh"])
                and not np.any((trace > 0) & (v["EMS", zone + " LocalCooling"] <= 0))
                and f"SET TrimLimit = {heater:.8f}" in code
                and f"SET GoalW = @WFnTdbRhPb SetT {t['dry_rh'] / 100:.8f} WeatherP"
                in code,
                "Integrated heater " + k,
            )
        else:
            require(
                ("EMS", key) not in v
                and "reheat_kwh" not in dev
                and "SET TrimLimit" not in code,
                "Unrated heat source " + k,
            )
        comfort(v, zone, cfg, month, awake, on, z)
        if fields:
            ordered = [k, r["unit"], f"{t['summer']:.2f}", f"{t['winter']:.2f}"]
            for a in ("occupied_c", "radiant_c", "occupied_rh"):
                ordered.append(" / ".join(f"{q:.1f}" for q in z[a]))
            ordered.extend(f"{z[a]:.2f}" for a in ("heat_unmet_h", "cool_unmet_h"))
            require(
                any(
                    fields[j : j + len(ordered)] == ordered
                    for j, x in enumerate(fields)
                    if x == k
                ),
                "Printed conditions " + k,
            )
    require(
        close(power, np.loadtxt(root / "hvac.csv", skiprows=1), 1e-6)
        and close(power.sum(), res["hvac_kwh"], 0.002)
        and close(power.max(), res["peak_kw"])
        and close(np.bincount(month, weights=power)[1:], res["monthly_hvac_kwh"], 0.001)
        and res["failed"] == sorted(k for k, z in res["rooms"].items() if z["issues"])
        and res["missing_paths"]
        == sorted(
            k
            for k, z in res["rooms"].items()
            if z["modelled_outdoor_lps"] + 1e-5 < z["required_outdoor_lps"]
        )
        and res["missing_plant"]
        == sorted(issued.keys() - spec.get("plant", {}).keys()),
        "Annual balance or unresolved scope",
    )
    if fields:
        require(
            f"{res['hvac_kwh']:.3f}" in fields and f"{res['peak_kw']:.3f}" in fields,
            "Printed energy",
        )


def verify(folder, issue, source, rows, fans, elements, fields, weather, drains):
    plan = read(folder / "plan.json")
    spec = read(folder / "layout.json")
    cfg = spec["simulation"]
    proof = issue["annual"]
    study = read(folder / "annual.json")
    issued = plan["room_layout"]["issued"]
    candidates = ["Base"] + [
        v["code"] for v in cfg.get("intake_coils", {}).get("options", [])
    ]
    require(
        "intake_coils" not in cfg or cfg["intake_coils"]["same_assembly"] is True,
        "Different intake assembly",
    )
    import check_routed_capacity

    count = len(candidates) * len(cfg["targets"])
    baseline, capacities, updated = check_routed_capacity.record(
        spec,
        read(folder / "initial-design.json"),
        issued,
        source,
        study,
        fields,
        {
            k: row["thermal"]["required"]
            for k, row in plan["room_layout"]["rooms"].items()
        },
    )
    require(
        weather is not None
        and sha(weather) == study["epw_sha256"] == cfg["epw_sha256"]
        and sha(folder / "annual.json") == proof["sha256"]
        and sha(folder / "initial-design.json") == proof["initial_sha256"]
        and source["controls"] == plan["controls"] == study["controls"]
        and len(study["trials"]) == count
        and proof["runs"] == 2 * (2 + count + len(capacities))
        and proof.get("outdoor_changes", [])
        == [t["changes"] for t in study.get("capacity_trials", [])]
        and rows.keys() == issued.keys() == study["decisions"].keys()
        and {v["unit"] for v in issued.values()} == study["controls"].keys()
        and not study["field_verified"]
        and not study["design_accepted"],
        "Annual source binding",
    )
    trials = study["trials"]
    require(
        proof["changed"]
        == sorted(k for k, v in study["decisions"].items() if v["trial"])
        and study["filter"] == cfg["filter"]
        and set(proof["cases"]) == {"declared", "outdoors"},
        "Annual control summary",
    )
    for key, r in issued.items():
        tag = r["unit"]
        t = source["controls"][tag]
        expected = [
            key,
            tag,
            r["fan"]["mark"],
            f"{r['scheduled_m3h']:.1f}",
            f"{r.get('ventilation', {}).get('scheduled_m3h', 0):.1f}",
            f"{t['summer']:.2f}",
            f"{t['winter']:.2f}",
            cfg["filter"],
        ]
        watts = cfg.get("humidity", {}).get("integrated_w", {}).get(r["selection"])
        if "humidity" in cfg:
            dry_setting, heater_rating = (
                (f"{t['dry_rh']:.1f}", f"{watts:.1f}")
                if "dry_rh" in t
                else ("Off", "-")
            )
            expected.extend([dry_setting, heater_rating])
        if "intake_coils" in cfg:
            expected.extend([t.get("intake", "-"), t.get("coil", "-")])
        require(rows[key] == expected, "Reopened seasonal schedule " + tag)
        thermal = plan["room_layout"]["rooms"][key]["thermal"]
        for case in ("declared", "outdoors"):
            final = study["issued"][case]["result"]["rooms"][key]
            before = trials[0]["cases"][case]["result"]["rooms"][key]
            require(
                final["people"] == thermal["people"]
                and close(final["required_outdoor_lps"], thermal["outdoor"]["lps"]),
                "Annual programme " + key,
            )
            if "humidity" in cfg:
                dev = final["units"]["Local"]
                printed = [
                    key,
                    tag,
                    dry_setting,
                    str(before["humidity"]["hours"]),
                    str(final["humidity"]["hours"]),
                    f"{final['occupied_rh'][1]:.2f}",
                    heater_rating,
                    f"{dev['peak'].get('reheat_w', 0):.2f}",
                    f"{dev.get('reheat_kwh', 0):.2f}",
                ]
                require(
                    any(
                        fields[j : j + len(printed)] == printed
                        for j, x in enumerate(fields)
                        if x == key
                    ),
                    "Printed humidity and heater " + key,
                )
            if "intake_coils" in cfg and "ventilation" in r:
                start = before["units"]["Outside"]
                end = final["units"]["Outside"]
                check = [
                    key,
                    r["ventilation"]["intake"]["unit"],
                    start["coil"],
                    t["coil"],
                    f"{start['occupied_limited_h']:.2f}",
                    f"{end['occupied_limited_h']:.2f}",
                    *(
                        f"{end['peak'][q]:.1f} / {end[q]:.1f}"
                        for q in ("sensible_w", "latent_w", "cooling_w", "heating_w")
                    ),
                ]
                require(
                    any(
                        fields[j : j + len(check)] == check
                        for j, x in enumerate(fields)
                        if x == key
                    ),
                    "Printed intake capacities " + key,
                )
            counts = [key, tag]
            for n in ("comfort", "sensitivity"):
                counts.extend(
                    [str(before[n]["inside_hours"]), str(final[n]["inside_hours"])]
                )
            counts.extend(
                [
                    str(
                        max(
                            final[q]["unavailable_hours"]
                            for q in ("comfort", "sensitivity")
                        )
                    ),
                    f"{final['hvac_kwh'] - before['hvac_kwh']:+.2f}",
                    "Review" if final["issues"] else "In range",
                ]
            )
            require(
                any(
                    fields[j : j + len(counts)] == counts
                    for j, x in enumerate(fields)
                    if x == key
                ),
                "Printed control outcomes " + key,
            )
        eligible = []
        capable = None
        if "intake_coils" in cfg and "ventilation" in r:
            capable = peak_coils(spec, r["ventilation"]["required"])
            observed = study["decisions"][key].get("peak_eligible_coils", candidates)
            require(observed == list(capable), "Peak coil options " + key)
        fallback = None
        for i, trial in enumerate(trials):
            rank, setting = divmod(i, len(cfg["targets"]))
            require(trial.get("assembly_rank", 0) == rank, "Unordered trials")
            option = dict(cfg["targets"][setting])
            if "intake_coils" in cfg and "ventilation" in r:
                option.update(
                    intake=r["ventilation"]["intake"]["unit"], coil=candidates[rank]
                )
            if watts is None:
                option.pop("dry_rh", None)
            require(
                trial["controls"][tag] == (t if key in study["protected"] else option),
                "Trial settings " + tag,
            )
            if capable is not None and trial["controls"][tag]["coil"] not in capable:
                continue
            if fallback is None:
                fallback = i
            v = [
                trial["cases"][c]["result"]["rooms"][key]
                for c in ("declared", "outdoors")
            ]
            if all(not q["issues"] for q in v):
                eligible.append((rank, max(q["hvac_kwh"] for q in v), i))
        require(fallback is not None, "No peak-capable trial " + key)
        win = min(eligible)[2] if eligible else fallback
        require(
            study["decisions"][key]["trial"] == win
            and trials[win]["controls"][tag] == t
            and study["decisions"][key]["feasible_trials"]
            == [i for _, _, i in eligible],
            "Control decision " + tag,
        )
    if "revision" not in issue:
        require(not study["protected"], "False control locks")
    runs = {str(i): trial for i, trial in enumerate(trials)}
    for i, trial in enumerate(study.get("capacity_trials", [])):
        runs["capacity-" + str(i)] = dict(
            cases=trial["cases"], controls=study["controls"]
        )
    for key in ("combined", "issued"):
        runs[key] = dict(cases=study[key], controls=study["controls"])
    for key, trial in runs.items():
        final = key == "issued"
        for case in ("declared", "outdoors"):
            entry = trial["cases"][case]
            root = folder / "annual" / key / case
            if final:
                ref = study["combined"][case]
                require(
                    ref["result"] == entry["result"]
                    and ref["engine"] == entry["engine"]
                    and all(
                        ref["files"][file] == entry["files"][file]
                        for file in ("climate.epw", "model.idf", "hvac.csv")
                    ),
                    "Combined annual run changed after reopening",
                )
            run(
                root,
                entry,
                updated
                if key in ("issued", "combined")
                else capacities.get(key, baseline),
                issued,
                trial["controls"],
                fans,
                elements,
                fields if final else None,
                source,
                drains,
            )
            if final:
                require(
                    all(
                        entry["result"][k] == v for k, v in proof["cases"][case].items()
                    ),
                    "Annual receipt " + case,
                )
    return dict(
        cases=proof["cases"],
        runs=proof["runs"],
        controls=source["controls"],
        protected=study["protected"],
    )
