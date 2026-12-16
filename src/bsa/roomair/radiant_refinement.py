"""Repeat an imbalanced comparison once with a matched minute reference."""

from . import annual, energy
from bsa.split_system import rating

MODES = ("base", "near_rating")
HOLD = "Sensitivity only. No equipment or setpoint change"


def triggers(trials):
    return [
        t["index"]
        for t in trials
        if any(t["results"][mode]["failed_h"] for mode in MODES)
    ]


def same_input(before, after, old):
    token = f"Timestep,{old};"
    if before.count(token) != 1 or before.replace(token, "Timestep,60;") != after:
        raise ValueError("Time resolution study changed another simulation input")


def baseline(root, rooms, rows, settings, decision, base, run):
    """One finer reference serves all failed options sharing the same air design."""
    from . import controls, radiant_study

    coarse = energy.zone_steps(settings)
    index = decision["selected"]
    folder = root / str(index)
    n = len(decision["attempts"])
    target = root / str(n)
    minute = dict(
        settings, simulation=dict(settings["simulation"], zone_timesteps_per_hour=60)
    )
    if run:
        annual.annual(
            target,
            rooms,
            rows,
            minute,
            run["weather"],
            run["exe"],
            targets=base["base"]["solar_targets"],
            screen=True,
        )
    receipt = target / "annual.json"
    result = controls.load(receipt, root)
    digest = energy.sha(receipt)
    if (
        result["weather_sha256"] != base["weather_sha256"]
        or result["cooling_basis"] != base["cooling_basis"]
    ):
        raise ValueError("Different weather or cooling point for minute replay")
    points = rating.estimate(rows, minute)["rooms"]
    for mode in MODES:
        if not run:
            annual.replay_base(
                target,
                rooms,
                rows,
                minute,
                result,
                mode=mode,
                cooling=points if mode == "near_rating" else None,
            )
        old, new = [
            radiant_study.read_inputs(
                path / mode, report[mode], root, base["weather_sha256"]
            )[0]
            for path, report in ((folder, base), (target, result))
        ]
        same_input(old, new, coarse)
        same_input(
            *[
                (path / mode / "in.idf").read_text(encoding="ascii")
                for path in (folder, target)
            ],
            coarse,
        )
    if digest != energy.sha(receipt):
        raise ValueError("Changed minute reference during inspection")
    decision["attempts"].append(
        dict(
            minute_reference=index,
            annual_sha256=digest,
            cases=controls.compact(result),
            reasons=[HOLD],
        )
    )
    return n, result, minute


def repeat(root, rooms, rows, settings, decision, base, study, run, trial):
    coarse = energy.zone_steps(settings)
    failed = triggers(study["trials"])
    data = dict(original_steps=coarse, failed=failed, reference=None, trials=[])
    if not failed:
        data["stop"] = "No receiver imbalance"
    elif coarse == 60:
        data["stop"] = "Already at the one minute limit"
    else:
        n, reference, minute = baseline(
            root, rooms, rows, settings, decision, base, run
        )
        data.update(reference=n, stop="One paired repeat completed")
        for t in study["trials"]:
            if t["index"] not in failed:
                continue
            finer = trial(t["zone"], t["option"], n, reference, minute)
            finer.update(original=t["index"])
            data["trials"].append(finer)
    study["refinement"] = data
