"""Authorised thermostat choices in the split issue, before native authoring."""

from collections import Counter
import json
import math

from bsa import workspace
from bsa.split_system import layout, rating, wind_design
from bsa.unit_selection import capacity, temperatures
from . import annual, comfort_shift, energy, zoned_control, preheat, startup, thermal_loads

MODES = ("base", "near_rating")


def validate(b):
    cfg = b["control_study"]
    if (
        not b.get("split")
        or not isinstance(cfg, dict)
        or set(cfg) - {"solar_control", "preheat", "ventilation_pressure", "radiant"}
        != {"source", "heating_c", "max_extra_kwh"}
    ):
        raise ValueError(
            "Specify split control alternatives, annual electricity allowance and source"
        )
    zoned_control.validate(b)
    if "ventilation_pressure" in cfg:
        from bsa.split_system import ventilation_pressure

        ventilation_pressure.validate(b)
    if "preheat" in cfg:
        preheat.validate(b)
    if "radiant" in cfg:
        from . import radiant_model

        radiant_model.validate(b)
    values = cfg["heating_c"]
    source = cfg["source"]
    if (
        not isinstance(source, str)
        or not source.isascii()
        or not source.isprintable()
        or not source.strip()
        or len(source) > 110
    ):
        raise ValueError("Provide a printable authority for the control choices")
    if (
        not isinstance(values, list)
        or not (0 if "radiant" in cfg else 1)
        <= len(values) + len(cfg.get("preheat", {}).get("heating_c", []))
        <= 6
        or any(
            type(t) not in (int, float) or not math.isfinite(t)
            for t in values + [cfg["max_extra_kwh"]]
        )
    ):
        raise ValueError(
            "One to six finite heating choices and a finite energy allowance required"
        )
    if (
        cfg["max_extra_kwh"] < 0
        or len(set(values)) != len(values)
        or any(
            not b["loads"]["cold_c"] < t < b["loads"]["cool_c"]
            or t == b["loads"]["heat_c"]
            or round(t, 2) != t
            for t in values
        )
    ):
        raise ValueError(
            "Check heating alternatives, precision, deadband and annual limit"
        )


def target_keys(reports):
    targets = set()
    for mode in MODES:
        for k, z in reports[mode]["zones"].items():
            if "comfort_hours" in reports[mode] and not z["unmet_pass"]:
                targets.add(k)
            for condition in ("comfort", "sensitivity"):
                if z[condition]["status"] != "pass":
                    targets.add(k)
    return sorted(targets)


def room_checks(was, z):
    failures = []
    for condition in ("comfort", "sensitivity"):
        value = z[condition]
        if (
            value["status"] != "pass"
            or value["unavailable_hours"]
            or value["inside_hours"] < was[condition]["inside_hours"]
        ):
            failures.append(condition)
    if not z["unmet_pass"] or any(
        z[t] > was[t] + 1e-7 for t in ("unmet_heating_h", "unmet_cooling_h")
    ):
        failures.append("unmet hours")
    return failures


def assess(first, result, cfg):
    reasons = []
    for mode in MODES:
        a = first[mode]
        q = result[mode]
        if (
            set(q["zones"]) != set(a["zones"])
            or q["hours"] != 8760
            or q.get("electricity_basis") != a.get("electricity_basis")
            or q.get("operation", {}).get("periods")
            != a.get("operation", {}).get("periods")
            or q["shgc"] != a["shgc"]
        ):
            raise ValueError("Different simulation scope")
        if (
            not math.isfinite(q["total_kwh"])
            or q["total_kwh"] > a["total_kwh"] + cfg["max_extra_kwh"] + 1e-7
        ):
            reasons.append(mode + " annual allowance")
        if Counter(q["warnings"]) - Counter(a["warnings"]):
            reasons.append(mode + " new simulation warning")
        if "preheat" in cfg:
            if "startup" in a or "startup" in q or "refine_step_c" in cfg["preheat"]:
                if any(set(r.get("startup", {})) != set(r["zones"]) for r in (a, q)):
                    raise ValueError("Incomplete preheat coil evidence")
                reasons.extend(startup.check(a["startup"], q["startup"], mode))
                if "coil_steps" in a or "coil_steps" in q:
                    from . import coil_steps

                    if any(
                        set(r.get("coil_steps", {})) != set(r["zones"]) for r in (a, q)
                    ):
                        raise ValueError("Incomplete HVAC time-step evidence")
                    reasons.extend(
                        coil_steps.check(a["coil_steps"], q["coil_steps"], mode)
                    )
            peak = q["hvac_peak_hour_kw"]
            if (
                not math.isfinite(peak)
                or peak
                > a["hvac_peak_hour_kw"] + cfg["preheat"]["max_extra_peak_kw"] + 1e-7
            ):
                reasons.append(mode + " peak allowance")
        for k, z in q["zones"].items():
            was = a["zones"][k]
            reasons.extend(f"{mode} {k} {why}" for why in room_checks(was, z))
    return reasons


def compact(report):
    return {
        mode: dict(
            total_kwh=q["total_kwh"],
            peak_kw=q["peak_hour_kw"],
            **(
                dict(hvac_peak_kw=q["hvac_peak_hour_kw"])
                if "hvac_peak_hour_kw" in q
                else {}
            ),
            warnings=len(q["warnings"]),
            **(
                dict(occupied_sha256=comfort_shift.signature(q))
                if "occupied_states" in q
                else {}
            ),
            **(dict(startup=q["startup"]) if "startup" in q else {}),
            **(dict(coil_steps=q["coil_steps"]) if "coil_steps" in q else {}),
            rooms={
                k: dict(
                    heat_c=z["heat_c"],
                    comfort=z["comfort"]["inside_hours"],
                    sensitivity=z["sensitivity"]["inside_hours"],
                    hours=z["comfort"]["hours"],
                    unmet_h=z["unmet_cooling_h"] + z["unmet_heating_h"],
                )
                for k, z in q["zones"].items()
            },
        )
        for mode in MODES
        for q in [report[mode]]
    }


def choose(records, targets):
    if not targets:
        return 0, "No comfort change needed"
    choices = [i for i, r in enumerate(records[1:], 1) if not r["reasons"]]
    if not choices:
        return 0, "Hold original settings for review"
    return min(
        choices,
        key=lambda i: (
            records[i]["cases"]["base"]["total_kwh"],
            records[i]["cases"]["near_rating"]["total_kwh"],
            i,
        ),
    ), "Lowest annual electricity among passing changes"


def load(path, root):
    if (
        not path.resolve().is_relative_to(root.resolve())
        or not workspace.allowed(path)
        or not path.is_file()
    ):
        raise ValueError("Missing control evidence")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def prediction(rooms, rows, b):
    if "parallel_service" in b.get("split", {}):
        from bsa.split_system import parallel

        aligned = []
        for c, t in zip(parallel.mapping(rooms, b, rows), rows, strict=True):
            scene = {}
            parallel.bind(scene, c["zone"], c, b)
            duty = scene["circuit_duty"]
            try:
                product = capacity.choose(duty, b, c["parent"])
            except ValueError:
                return [], t["key"] + " insufficient capacity"
            if product[:2] != [t["indoor"], t["outdoor"]]:
                return [], t["key"] + " equipment change required"
            if c["index"] == 0 and "room_program" in b:
                duty["program"] = thermal_loads.duty(c["parent"], b)["program"]
            aligned.append(dict(t, **duty, balanced_pa=t["services"]["air"]["fan_pa"]))
        return aligned, None
    aligned = []
    for r, t in zip(rooms, rows, strict=True):
        if r["key"] != t["key"] or r["id"] != t["room"]:
            raise ValueError("Control room order")
        duty = thermal_loads.duty(r, b)
        try:
            product = capacity.choose(duty, b, r)
        except ValueError:
            return [], t["key"] + " insufficient capacity"
        if product[:2] != [t["indoor"], t["outdoor"]]:
            return [], t["key"] + " equipment change required"
        aligned.append(dict(t, **duty, balanced_pa=t["services"]["air"]["fan_pa"]))
    return aligned, None


def study(root, m, b, plan, rooms, *, run=None):
    """Write or independently replay a bounded set of annual simulations."""
    cfg = b["control_study"]
    original = root / "original.json"
    if run:
        root.mkdir()
        original.write_bytes(run["raw"])
    initial = load(original, root)
    siting = (
        (run.get("automatic") and wind_design.eligible(m, b))
        if run
        else ("siting" in plan.get("control_study", {}))
    )
    if "control_study" in initial or any(
        initial.get(k) != plan.get(k)
        for k in ("building", "input_sha256", "choices", "revision")
        if k != "choices" or not siting or run
    ):
        raise ValueError("Original control plan identity")
    _, rows, _, _ = layout.resolve(m, b, initial["choices"])
    records = []
    results = []

    def evaluate(trial, heating):
        number = len(records)
        current = dict(b, _room_heat_c=heating, _preheat=trial.get("preheat", {}))
        if "fan_pa" in trial:
            current["_ventilation_pa"] = trial["fan_pa"]
        glazing = trial.get("solar_targets", [])
        records.append(trial)
        prepared, problem = prediction(rooms, rows, current)
        if problem:
            if not number:
                raise ValueError(problem)
            trial["reasons"] = [problem]
            results.append(None)
            return
        from bsa.split_system import parallel

        prepared, current = parallel.thermal(rooms, prepared, current)
        points = rating.estimate(prepared, current)["rooms"]
        if set(points) != {r["key"] for r in rooms}:
            raise ValueError("Verified product pairing needed for control study")
        folder = root / str(number)
        path = folder / "annual.json"
        if run:
            annual.annual(
                folder,
                rooms,
                prepared,
                current,
                run["weather"],
                run["exe"],
                targets=glazing,
                screen=True,
            )
        result = load(path, root)
        if run and "preheat" in cfg and any("startup" not in result[m] for m in MODES):
            raise ValueError("Missing startup meter evidence")
        if any(result[mode]["solar_targets"] != glazing for mode in MODES):
            raise ValueError("Trial solar target mismatch")
        if not run:
            for mode in MODES:
                annual.replay_base(
                    folder,
                    rooms,
                    prepared,
                    current,
                    result,
                    mode=mode,
                    cooling=points if mode == "near_rating" else None,
                )
        results.append(result)
        trial.update(
            annual_sha256=energy.sha(path),
            cases=compact(result),
            reasons=assess(results[0], result, cfg),
        )
        if number:
            # Compare a fan trim with its selected air controls, not a rejected thermostat.
            source = chosen if "fan_pa" in trial else 0
            trial.update(comfort_shift.trial(results[source], result, current, source))
            if "hourly" in trial and "fan_pa" not in trial:
                affected = set(heating) | set(glazing) | set(trial.get("preheat", {}))
                trial["reasons"].extend(
                    comfort_shift.protect(trial["hourly"], affected)
                )

    evaluate(dict(heating_c=b["loads"]["heat_c"]), {})
    targets = target_keys(results[0])
    if targets:
        for value in sorted(cfg["heating_c"]):
            evaluate(dict(heating_c=value), {k: value for k in targets})
        if "preheat" in cfg:
            eligible = preheat.candidates(results[0], targets)
            if eligible:
                for value in startup.choices(b):
                    evaluate(
                        dict(heating_c=value, preheat=dict.fromkeys(eligible, value)),
                        {},
                    )
    chosen, why = choose(records, targets)
    if targets and not chosen:
        extra = zoned_control.propose(
            b, rooms, targets, results[: 1 + len(cfg["heating_c"])]
        )
        if extra:
            evaluate(extra, extra["room_heat_c"])
            chosen, why = choose(records, targets)
            if chosen:
                why = "Combined room changes passed both annual checks"
    selected_trial = records[chosen]
    if "preheat" in selected_trial:
        selection = {}
    elif "room_heat_c" in selected_trial:
        selection = selected_trial["room_heat_c"]
    else:
        selection = {k: selected_trial["heating_c"] for k in targets} if chosen else {}
    decision = dict(
        original_sha256=energy.sha(original),
        targets=targets,
        attempts=records,
        selected=chosen,
        heat_c=selection,
        reason=why,
        source=cfg["source"],
        max_extra_kwh=cfg["max_extra_kwh"],
    )
    if "solar_control" in cfg:
        decision.update(
            solar_control=cfg["solar_control"],
            shgc=b["simulation"]["shgc"],
            variant_shgc=b["simulation"]["variant_shgc"],
            solar_targets=selected_trial.get("solar_targets", []),
        )
    if "preheat" in cfg:
        decision.update(preheat=cfg["preheat"], preheat_period=preheat.period(b))
    effective = dict(b, _room_heat_c=selection, _preheat=preheat.choice(decision))
    original_siting = initial
    if siting:
        coordinated = bool(run) or "coordination" in plan["control_study"]["siting"]
        folder = root / str(chosen)
        initial, decision["siting"] = wind_design.study(
            m,
            effective,
            initial,
            folder,
            load(folder / "annual.json", root),
            coordinated=coordinated,
        )
    if "ventilation_pressure" in cfg:
        from bsa.split_system import ventilation_pressure

        vent = initial["balanced_ventilation"]
        selected_index, pressure = ventilation_pressure.study(
            b, vent, records, results, chosen, selection, evaluate
        )
        if siting and pressure["selected_pa"]:
            revised, exposure = wind_design.study(
                m,
                effective,
                original_siting,
                root / str(selected_index),
                results[selected_index],
                coordinated=coordinated,
            )
            if (
                revised["choices"] != initial["choices"]
                or revised["balanced_ventilation"] != vent
            ):
                pressure["trials"][-1]["reasons"].append("Outdoor layout changed")
                selected_index = chosen
                pressure["selected_pa"] = {}
            else:
                decision["siting"] = exposure
        decision.update(selected=selected_index, ventilation_pressure=pressure)
        targets_pa = pressure["selected_pa"]
        effective["_ventilation_pa"] = targets_pa
        initial["balanced_ventilation"] = ventilation_pressure.reprice(
            vent, b, targets_pa
        )
    _, selected, _, _ = layout.resolve(m, effective, initial["choices"])
    if "radiant" in cfg:
        from . import radiant_study

        # Sealed studies before the paired retry have only the original trials.
        saved = plan.get("control_study", {}).get("radiant", {})
        decision["radiant"] = radiant_study.study(
            root,
            rooms,
            selected,
            effective,
            decision,
            results,
            run,
            paired=bool(run) or "refinement" in saved,
            rated=bool(run)
            or "sizing" in saved
            or "fallback_supply_c" in cfg["radiant"],
        )
    if not run and (
        plan.get("control_study") != decision
        or plan["choices"] != initial["choices"]
        or "ventilation_pressure" in cfg
        and plan.get("balanced_ventilation") != initial["balanced_ventilation"]
    ):
        raise ValueError("Control study disagrees with replay")
    return effective, dict(initial, rooms=selected, control_study=decision)


def verify_final(plan, receipt, report, b):
    study = plan["control_study"]
    chosen = study["attempts"][study["selected"]]
    if compact(report) != chosen["cases"]:
        raise ValueError("Reopened installation changed the control comparison")
    selected = study.get("solar_targets", [])
    if (
        selected != chosen.get("solar_targets", [])
        or any(report[m].get("solar_targets", []) != selected for m in MODES)
        or receipt["survey"].get("solar_targets", {})
        != zoned_control.notes(selected, b)
    ):
        raise ValueError("Reopened solar control disagrees with trial")
    expect = {
        r["key"]: note(r, b)
        for r in plan["rooms"]
        if r.get("zone_key", r["key"]) == r["key"]
    }
    if receipt["survey"].get("control") != expect:
        raise ValueError("Reopened room control disagrees with planned heating")
    if any(
        z["heat_c"] != b["simulation"]["reference_heat_c"]
        for z in report["reference"]["zones"].values()
    ):
        raise ValueError("Reference thermostat changed")


def note(room, b):
    pressure = b.get("_ventilation_pa", {}).get(room.get("zone_key", room["key"]))
    return (
        f"Heat {temperatures.heating(room, b):g} C / Cool {b['loads']['cool_c']:g} C / Proposed"
        + preheat.note(room, b)
        + (f" / OA {pressure:g} Pa" if pressure else "")
    )


def status(study):
    return dict(
        changed=sorted(set(study["heat_c"]) | set(preheat.choice(study))),
        **(
            dict(solar_targets=study["solar_targets"])
            if "solar_targets" in study
            else {}
        ),
        reason=study["reason"],
        hold=bool(study["attempts"][study["selected"]]["reasons"]),
    )
