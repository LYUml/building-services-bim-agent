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
    routed_intake,
)
from bsa.issue_files import digest, save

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
    rooms = deepcopy(rooms)
    for r in rooms:
        r["targets"] = targets[r["machines"]["Local"]["tag"]]
        routed_intake.apply(r, b["simulation"])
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


def choose(trials, units, peak_options=None):
    """Require both envelopes and both speeds. Try approved intake coils in
    order, keeping the original if feasible. Leave scope gaps for review.
    """
    answer = {}
    for key, unit in units.items():
        options = []
        allowed = (peak_options or {}).get(key)
        fallback = None
        for i, t in enumerate(trials):
            # Locked rooms repeat their actual coil across all assembly ranks.
            if allowed is not None and t["controls"][unit].get("coil") not in allowed:
                continue
            if fallback is None:
                fallback = i
            rooms = [
                t["cases"][case]["result"]["rooms"][key] for case in envelope.CASES
            ]
            if any(r["issues"] for r in rooms):
                continue
            options.append(
                (t.get("assembly_rank", 0), max(r["hvac_kwh"] for r in rooms), i)
            )
        if fallback is None:
            raise ValueError("No permitted intake covers peak duty in " + key)
        winner = min(options)[2] if options else fallback
        answer[key] = dict(
            unit=unit,
            trial=winner,
            targets=trials[winner]["controls"][unit],
            feasible_trials=sorted(i for _, _, i in options),
            reason="first feasible assembly, lowest worst-case room electricity within project criteria"
            if options
            else "no complete thermal pass, retain first peak-capable setting for review",
        )
        if allowed is not None:
            answer[key]["peak_eligible_coils"] = list(allowed)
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
    locked = {k: v for k, v in units.items() if k not in released}
    proposals = list(routed_intake.trials(cfg))

    def setting(r, option, target):
        t = routed_moisture.control(target, r["machines"]["Local"])
        return routed_intake.target(r, cfg, option, t)

    for r in rooms:
        if r["id"] in locked and prior.get(locked[r["id"]]) not in [
            setting(r, option, target) for _, option, target in proposals
        ]:
            raise ValueError("Missing prior room control")
    trials = []
    for i, (rank, option, target) in enumerate(proposals):
        controls = {
            units[r["id"]]: prior[locked[r["id"]]]
            if r["id"] in locked
            else setting(r, option, target)
            for r in rooms
        }
        record = dict(
            assembly_rank=rank,
            controls=controls,
            cases=cases(out / "annual" / str(i), inputs, weather, exe, controls),
        )
        trials.append(record)
    layout = plan["room_layout"]
    peak_options = {
        key: routed_intake.eligible(layout["brief"], row["ventilation"]["required"])
        for key, row in layout["issued"].items()
        if "intake_coils" in cfg and "ventilation" in row
    }
    decisions = choose(trials, units, peak_options)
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
    routed_intake.verify(plan["room_layout"], targets)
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
    for tag, note in routed_intake.notes(targets).items():
        plan["nodes"][tag]["selection"] += note
    source["controls"] = deepcopy(targets)
    plan["controls"] = deepcopy(targets)


def replay(out, data, plan, receipt, weather, exe, study):
    targets = study["controls"]
    if targets != plan["controls"] or any(
        receipt["items"][k]["selection"] != plan["nodes"][k]["selection"]
        for k in (*targets, *routed_intake.notes(targets))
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
        **(
            dict(
                outdoor_changes=[trial["changes"] for trial in study["capacity_trials"]]
            )
            if "capacity_trials" in study
            else {}
        ),
        runs=(len(study["trials"]) + len(study.get("capacity_trials", [])) + 2)
        * len(envelope.CASES),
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
                    "wet_without_drain",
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
        or len(s["trials"]) != len(list(routed_intake.trials(cfg)))
        or s["epw_sha256"] != cfg["epw_sha256"]
    ):
        raise ValueError("Unbound annual settings")
    routed_intake.verify(plan["room_layout"], s["controls"])
    cases_by_run = {str(i): t["cases"] for i, t in enumerate(s["trials"])}
    for i, t in enumerate(s.get("capacity_trials", [])):
        cases_by_run[f"capacity-{i}"] = t["cases"]
    cases_by_run["combined"] = s["combined"]
    cases_by_run["issued"] = s["issued"]
    if "capacity_trials" in s and (
        proof.get("outdoor_changes") != [t["changes"] for t in s["capacity_trials"]]
        or proof["runs"] != len(cases_by_run) * len(envelope.CASES)
    ):
        raise ValueError("Unbound outdoor capacity trials")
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
