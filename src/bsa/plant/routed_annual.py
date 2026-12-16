"""Size-limited room trials, control choice and native replay on both envelopes."""

from copy import deepcopy
import runpy

import numpy as np

from bsa import workspace
from bsa.module_contract import read_json
from bsa.roomair import energy
from . import (
    routed_envelope as envelope,
    routed_control,
    routed_balance,
    routed_moisture,
)
from .issue import digest, save

FILES = (
    "model.idf",
    "climate.epw",
    "completion.json",
    "eplusout.sql",
    "eplusout.err",
    "hvac.csv",
    "balance.json",
)
INDEX = "annual.json"


def run_case(root, rooms, b, weather, exe, targets):
    for r in rooms:
        r["targets"] = targets[r["machines"]["Local"]["tag"]]
    site = energy.weather(weather, b)
    model = routed_control.model(rooms, b, site)
    done = energy.execute(root, weather, exe, model, expand=False)
    if (
        digest(root / "climate.epw") != b["simulation"]["epw_sha256"]
        or (root / "model.idf").read_text(encoding="ascii") != model
        or not done["completion_verified"]
    ):
        raise ValueError("Check annual simulation inputs")
    result, hourly = routed_balance.review(root, rooms, b)
    np.savetxt(root / "hvac.csv", hourly, fmt="%.12f", header="hvac_kwh", comments="")
    save(root / "balance.json", result)
    return dict(
        result=result,
        files={name: digest(root / name) for name in FILES},
        engine=done["engine_sha256"],
        status=done["status"],
    )


def options(data, plan, items):
    return {case: envelope.inputs(data, plan, items, case) for case in envelope.CASES}


def cases(out, inputs, weather, exe, controls):
    return {
        case: run_case(out / case, rooms, b, weather, exe, controls)
        for case, (rooms, b) in inputs.items()
    }


def choose(trials, units):
    """Require both weather-boundary cases and both speeds. Preserve the
    starting setting on failure. No credit for a missing PMV or missing path.
    """
    answer = {}
    for key, unit in units.items():
        options = []
        for i, t in enumerate(trials):
            rooms = [
                t["cases"][case]["result"]["rooms"][key] for case in envelope.CASES
            ]
            if any(r["issues"] for r in rooms):
                continue
            options.append((max(r["hvac_kwh"] for r in rooms), i))
        winner = min(options)[1] if options else 0
        answer[key] = dict(
            unit=unit,
            trial=winner,
            targets=trials[winner]["controls"][unit],
            feasible_trials=sorted(i for _, i in options),
            reason="lowest worst-case room electricity within both comfort and unmet limits"
            if options
            else "no complete thermal pass, retain initial control for review",
        )
    return answer


def prepare(out, data, plan, weather, prior, released):
    if weather is None:
        raise ValueError("Annual design requires its station EPW")
    inputs = options(data, plan, None)
    rooms, b = inputs["declared"]
    cfg = b["simulation"]
    energy.weather(weather, b)
    exe = runpy.run_path(str(workspace.ROOT / "scripts/setup_energy.py"))["restore"](
        room_air=True
    )[0]
    units = {r["id"]: r["machines"]["Local"]["tag"] for r in rooms}
    devices = {r["id"]: r["machines"]["Local"] for r in rooms}
    locked = {k: v for k, v in units.items() if k not in released}
    if any(prior.get(tag) not in cfg["targets"] for tag in locked.values()):
        raise ValueError("Missing prior room control")
    trials = []
    for i, target in enumerate(cfg["targets"]):
        controls = {
            tag: prior[tag]
            if k in locked
            else routed_moisture.control(target, devices[k])
            for k, tag in units.items()
        }
        record = dict(
            controls=controls,
            cases=cases(out / "annual" / str(i), inputs, weather, exe, controls),
        )
        trials.append(record)
    decisions = choose(trials, units)
    answer = {v["unit"]: v["targets"] for v in decisions.values()}
    if any(answer[tag] != prior[tag] for tag in locked.values()):
        raise ValueError("Annual change escaped the released room set")
    # Adaptive system timesteps can change when other rooms switch targets.
    # Verify the combined design before opening Revit. Keep failed proposals
    # outside the issued graph, with the original design available for rollback.
    combined = cases(out / "annual" / "combined", inputs, weather, exe, answer)
    for case, entry in combined.items():
        for key, decision in decisions.items():
            ref = trials[decision["trial"]]["cases"][case]["result"]["rooms"][key]
            value = entry["result"]["rooms"][key]
            if set(value["issues"]) - set(ref["issues"]):
                raise ValueError("Combined control introduces new room failure " + key)
    return exe, dict(
        schema="bsa.routed-annual/1",
        combined=combined,
        trials=trials,
        decisions=decisions,
        controls=answer,
        protected=sorted(locked),
        epw_sha256=cfg["epw_sha256"],
        filter=cfg["filter"],
        field_verified=False,
        design_accepted=False,
    )


def apply(plan, source, study):
    targets = study["controls"]
    for tag, t in targets.items():
        plan["nodes"][tag]["selection"] += (
            f" | Summer {t['summer']:.2f} Winter {t['winter']:.2f} C"
        )
        if "dry_rh" in t:
            s = plan["room_layout"]["brief"]["simulation"]
            rating = s["humidity"]["integrated_w"][source["nodes"][tag]["selection"]]
            plan["nodes"][tag]["selection"] += (
                f" | Dry {t['dry_rh']:.1f}% RH Electric {rating:.1f} W"
            )
    source["controls"] = deepcopy(targets)
    plan["controls"] = deepcopy(targets)


def replay(out, data, plan, receipt, weather, exe, study):
    targets = study["controls"]
    if targets != plan["controls"] or any(
        receipt["items"][k]["selection"] != plan["nodes"][k]["selection"]
        for k in targets
    ):
        raise ValueError("Annual controls changed on native reopen")
    results = cases(
        out / "annual" / "issued",
        options(data, plan, receipt["items"]),
        weather,
        exe,
        targets,
    )
    study["issued"] = results
    check_combined(study["combined"], results)
    save(out / INDEX, study)
    return dict(
        sha256=digest(out / INDEX),
        runs=(len(study["trials"]) + 2) * len(envelope.CASES),
        changed=sorted(k for k, v in study["decisions"].items() if v["trial"]),
        cases={
            case: {
                k: v["result"][k]
                for k in (
                    "hvac_kwh",
                    "peak_kw",
                    "failed",
                    "missing_paths",
                    "missing_plant",
                    "warnings",
                )
            }
            for case, v in results.items()
        },
    )


def check_combined(combined, results):
    for case in envelope.CASES:
        ref = combined[case]
        entry = results[case]
        if (
            entry["result"] != ref["result"]
            or entry["engine"] != ref["engine"]
            or any(
                entry["files"][name] != ref["files"][name]
                for name in ("model.idf", "climate.epw", "hvac.csv")
            )
        ):
            raise ValueError(
                "Annual model or response changed after native reopen " + case
            )


def sealed(folder, proof, plan):
    def check(name, sha):
        path = folder / name
        if (
            not path.resolve().is_relative_to(folder)
            or not path.is_file()
            or digest(path) != sha
        ):
            raise ValueError("Changed annual evidence " + name)
        return path

    check("initial-design.json", proof["initial_sha256"])
    s = read_json(check(INDEX, proof["sha256"]))
    cfg = plan["room_layout"]["brief"]["simulation"]
    if (
        s["controls"] != plan["controls"]
        or len(s["trials"]) != len(cfg["targets"])
        or s["epw_sha256"] != cfg["epw_sha256"]
    ):
        raise ValueError("Unbound annual settings")
    cases_by_run = {str(i): t["cases"] for i, t in enumerate(s["trials"])}
    cases_by_run["combined"] = s["combined"]
    cases_by_run["issued"] = s["issued"]
    check_combined(s["combined"], s["issued"])
    for run, cases in cases_by_run.items():
        for case in envelope.CASES:
            rec = cases[case]
            if rec["files"]["climate.epw"] != cfg["epw_sha256"]:
                raise ValueError("Annual climate changed")
            for name in FILES:
                file = check(f"annual/{run}/{case}/{name}", rec["files"][name])
                if name == "balance.json" and read_json(file) != rec["result"]:
                    raise ValueError("Annual result changed")
