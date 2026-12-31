"""Authorised thermostat choices in the split issue, before native authoring."""

import math

from bsa.split_system import layout, rating, wind_design
from bsa.unit_selection import temperatures
from . import annual, comfort_shift, energy, zoned_control, preheat, startup
from .control_checks import MODES as MODES, target_keys as target_keys, room_checks as room_checks
from .control_evidence import load as load
from .control_prediction import prediction as prediction
from .control_result import assess as assess, choose as choose, compact as compact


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
        from bsa.split_system import service_zones

        prepared, current = service_zones.thermal(rooms, prepared, current)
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
