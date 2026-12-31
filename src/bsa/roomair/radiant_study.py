"""Replayable water emitter trials after the deployable split controls are fixed."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import sqlite3

from bsa import workspace
from bsa.split_system import service_zones, rating
from . import (
    annual,
    coil_steps,
    comfort_shift,
    completion,
    control_checks,
    control_evidence,
    control_prediction,
    control_result,
    energy,
    preheat,
    radiant_model,
)
from .control_checks import MODES as MODES
from .control_evidence import read_inputs as read_inputs

HOLD = "Confirm emitter, plant, routes and native connections"


def simulate(target, parent, root, baseline, rooms, rows, settings, proposal, exe):
    """Generate or reconstruct an expanded trial from the selected air-only case."""
    epw_hash = settings["simulation"]["epw_sha256"]
    if baseline["weather_sha256"] != epw_hash:
        raise ValueError("Water trial weather mismatch")
    points = rating.estimate(rows, settings)["rooms"]
    receipt = target / "annual.json"
    saved = control_evidence.load(receipt, root) if not exe else None

    def inspect(mode):
        reference = baseline[mode]
        src, epw = read_inputs(parent / mode, reference, root, epw_hash)
        text = radiant_model.model(src, proposal)
        if "coil_steps" not in reference:
            text += coil_steps.requests(rooms)
        out = target / mode
        if exe:
            done = energy.execute(out, epw, exe, text, expand=False)
            case = dict(
                completion=done["status"],
                warnings=annual.reviewed_warnings(out / "eplusout.err"),
                idf_sha256=energy.sha(out / "model.idf"),
                sql_sha256=done["artifacts"]["eplusout.sql"],
            )
        else:
            case = saved[mode]
        copy, _ = read_inputs(out, case, root, epw_hash)
        template = out / "in.idf"
        if (
            not workspace.allowed(template)
            or not template.resolve().is_relative_to(root.resolve())
            or copy != text
            or energy.sha(template) != case["idf_sha256"]
            or reference["zone_timesteps_per_hour"] != energy.zone_steps(settings)
        ):
            raise ValueError(
                "Radiant case has different controls or simulation settings"
            )
        hashes = completion.replay(out, case, annual.reviewed_warnings)
        sql = out / "eplusout.sql"
        with closing(
            sqlite3.connect(sql.resolve().as_uri() + "?mode=ro", uri=True)
        ) as con:
            reading = annual.summary(
                con,
                rooms,
                rows,
                settings,
                rating_points=points if mode == "near_rating" else None,
                detailed=True,
                emitter=proposal,
            )
        if not exe and "occupied_states" not in case:
            reading.pop("occupied_states", None)
        expected = {
            **hashes,
            sql: case["sql_sha256"],
            template: case["idf_sha256"],
            out / "model.idf": case["idf_sha256"],
            out / "climate.epw": epw_hash,
        }
        if any(energy.sha(path) != value for path, value in expected.items()):
            raise ValueError("Changed radiant evidence during review")
        return mode, dict(
            **reading,
            **{
                key: case[key]
                for key in ("completion", "warnings", "idf_sha256", "sql_sha256")
            },
            **{
                key: reference[key]
                for key in (
                    "zone_timesteps_per_hour",
                    "shgc",
                    "solar_targets",
                    "heat_c",
                    "room_heat_c",
                )
            },
            parent_idf_sha256=reference["idf_sha256"],
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        report = dict(pool.map(inspect, MODES))
    report.update(
        construction_approved=False, weather_sha256=epw_hash, emitter=proposal
    )
    if exe:
        with receipt.open("x", encoding="utf8") as f:
            json.dump(report, f, allow_nan=False)
    elif report != saved:
        raise ValueError("Changed radiant annual summary or evidence")
    return report, energy.sha(receipt)


def compare(baseline, report, cfg, zone):
    reasons = control_result.assess(baseline, report, cfg)
    rows = {}
    for mode in MODES:
        old = baseline[mode]
        case = report[mode]
        data = case["radiant"]
        reasons.extend(f"{mode} {zone} {issue}" for issue in data["problems"])
        prior = old["zones"][zone]
        after = case["zones"][zone]
        overlap = data["coil_overlap"]
        rows[mode] = dict(
            before_h=[prior[k]["inside_hours"] for k in ("comfort", "sensitivity")],
            after_h=[after[k]["inside_hours"] for k in ("comfort", "sensitivity")],
            unmet_h=after["unmet_heating_h"] + after["unmet_cooling_h"],
            extra_kwh=case["hvac_kwh"] - old["hvac_kwh"],
            extra_peak_kw=case["hvac_peak_hour_kw"] - old["hvac_peak_hour_kw"],
            **{
                k: data[k]
                for k in (
                    "source_kwh",
                    "hot_water_kwh",
                    "radiation_kwh",
                    "surface_kwh",
                    "pump_kwh",
                    "error_kwh",
                    "failed_h",
                    "first_failed_hour",
                    "problems",
                )
            },
            mixed_h=len(overlap["hours"]),
            coincident_steps=overlap["same_step_count"],
            **(dict(output=data["output"]) if "output" in data else {}),
        )
    return rows, reasons


def study(root, rooms, selected, b, decision, results, run, *, paired=True, rated=True):
    """Each option targets one missing duty. Never combine isolated improvements."""
    cfg = b["control_study"]
    spec = cfg["radiant"]
    index = decision["selected"]
    baseline = results[index]
    targets = preheat.candidates(baseline, control_checks.target_keys(baseline))
    study = dict(
        baseline=index, targets=targets, policy=spec, trials=[], installed=False
    )
    if not targets:
        return study
    equipment, problem = control_prediction.prediction(rooms, selected, b)
    if problem:
        raise ValueError("Radiant trial could not recover selected system. " + problem)
    rows, settings = service_zones.thermal(rooms, equipment, b)
    by_key = {r["key"]: r for r in rooms}
    chosen = {}
    if rated:
        from . import emitter
        from bsa.unit_selection.temperatures import heating

        study["sizing"] = []
        duty = {row["key"]: row["heating_w"] for row in rows}
        for key in targets:
            for i, opt in enumerate(spec["options"]):
                proposed, points = emitter.select(
                    by_key[key],
                    spec,
                    opt,
                    heating(by_key[key], settings),
                    duty[key],
                )
                chosen[key, i] = proposed
                study["sizing"].append(
                    dict(
                        zone=key, option=i, points=points, eligible=proposed is not None
                    )
                )

    def trial(key, opt, source, reference, inputs):
        n = len(decision["attempts"])
        proposal = (
            chosen[key, spec["options"].index(opt)]
            if rated
            else radiant_model.proposal(by_key[key], spec, opt)
        )
        report, digest = simulate(
            root / str(n),
            root / str(source),
            root,
            reference,
            rooms,
            rows,
            inputs,
            proposal,
            run["exe"] if run else None,
        )
        observed, reasons = compare(reference, report, cfg, key)
        shifts = comfort_shift.trial(reference, report, inputs, source)
        if shifts:
            reasons.extend(comfort_shift.protect(shifts["hourly"], {key}))
        decision["attempts"].append(
            dict(
                radiant=proposal,
                **shifts,
                annual_sha256=digest,
                cases=control_result.compact(report),
                reasons=[*reasons, HOLD],
            )
        )
        return dict(
            index=n,
            zone=key,
            option=opt,
            results=observed,
            comparison_pass=not reasons,
            hold=HOLD,
        )

    for key in targets:
        for i, opt in enumerate(spec["options"]):
            if rated and chosen[key, i] is None:
                continue
            study["trials"].append(trial(key, opt, index, baseline, settings))
    if paired:
        from . import radiant_refinement

        radiant_refinement.repeat(
            root, rooms, rows, settings, decision, baseline, study, run, trial
        )
    return study
