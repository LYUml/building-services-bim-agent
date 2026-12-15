"""Authorised thermostat choices in the split issue, before native authoring."""

from collections import Counter
import json
import math

from bsa import workspace
from bsa.split_system import layout, rating, wind_design
from . import annual, design, energy

MODES = ("base", "near_rating")


def validate(b):
    cfg = b["control_study"]
    if (
        not b.get("split")
        or not isinstance(cfg, dict)
        or set(cfg) != {"source", "heating_c", "max_extra_kwh"}
    ):
        raise ValueError(
            "Specify split control alternatives, annual electricity allowance and source"
        )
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
        or not 1 <= len(values) <= 6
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
            for condition in ("comfort", "sensitivity"):
                if z[condition]["status"] != "pass":
                    targets.add(k)
    return sorted(targets)


def assess(first, result, cfg):
    reasons = []
    for mode in MODES:
        a = first[mode]
        q = result[mode]
        if (
            set(q["zones"]) != set(a["zones"])
            or q["hours"] != 8760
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
        for k, z in q["zones"].items():
            was = a["zones"][k]
            for condition in ("comfort", "sensitivity"):
                value = z[condition]
                if (
                    value["status"] != "pass"
                    or value["unavailable_hours"]
                    or value["inside_hours"] < was[condition]["inside_hours"]
                ):
                    reasons.append(f"{mode} {k} {condition}")
            if not z["unmet_pass"] or any(
                z[t] > was[t] + 1e-7 for t in ("unmet_heating_h", "unmet_cooling_h")
            ):
                reasons.append(f"{mode} {k} unmet hours")
    return reasons


def compact(report):
    return {
        mode: dict(
            total_kwh=q["total_kwh"],
            peak_kw=q["peak_hour_kw"],
            warnings=len(q["warnings"]),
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
                product = design.choose(duty, b)
            except ValueError:
                return [], t["key"] + " insufficient capacity"
            if product[:2] != [t["indoor"], t["outdoor"]]:
                return [], t["key"] + " equipment change required"
            if c["index"] == 0 and "room_program" in b:
                duty["program"] = design.duty(c["parent"], b)["program"]
            aligned.append(dict(t, **duty, balanced_pa=t["services"]["air"]["fan_pa"]))
        return aligned, None
    aligned = []
    for r, t in zip(rooms, rows, strict=True):
        if r["key"] != t["key"] or r["id"] != t["room"]:
            raise ValueError("Control room order")
        duty = design.duty(r, b)
        try:
            product = design.choose(duty, b)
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
    targets = []
    for number, value in enumerate([b["loads"]["heat_c"], *sorted(cfg["heating_c"])]):
        if number and not targets:
            break
        current = dict(b, _room_heat_c={k: value for k in targets})
        trial = dict(heating_c=value)
        records.append(trial)
        prepared, problem = prediction(rooms, rows, current)
        if problem:
            if not number:
                raise ValueError(problem)
            trial["reasons"] = [problem]
            continue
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
                screen=True,
            )
        result = load(path, root)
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
        if number == 0:
            first = result
            targets = target_keys(first)
        trial.update(
            annual_sha256=energy.sha(path),
            cases=compact(result),
            reasons=assess(first, result, cfg),
        )
    chosen, why = choose(records, targets)
    selection = {k: records[chosen]["heating_c"] for k in targets} if chosen else {}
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
    effective = dict(b, _room_heat_c=selection)
    if siting:
        folder = root / str(chosen)
        initial, decision["siting"] = wind_design.study(
            m, effective, initial, folder, load(folder / "annual.json", root)
        )
    if not run and (
        plan.get("control_study") != decision or plan["choices"] != initial["choices"]
    ):
        raise ValueError("Control study disagrees with replay")
    _, selected, _, _ = layout.resolve(m, effective, initial["choices"])
    return effective, dict(initial, rooms=selected, control_study=decision)


def verify_final(plan, receipt, report, b):
    study = plan["control_study"]
    chosen = study["attempts"][study["selected"]]
    if compact(report) != chosen["cases"]:
        raise ValueError("Reopened installation changed the control comparison")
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
    return f"Heat {design.heating(room, b):g} C / Cool {b['loads']['cool_c']:g} C / Proposed"


def status(study):
    return dict(
        changed=sorted(study["heat_c"]),
        reason=study["reason"],
        hold=bool(study["attempts"][study["selected"]]["reasons"]),
    )
