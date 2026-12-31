"""Separate installed air choices, provisional water trials and paired minute retries."""

from .control_checks import MODES
from .simulation_time import zone_steps


def air_trials(study):
    """Only the leading air trials can supply the installed system."""
    attempts = study.get("attempts") if isinstance(study, dict) else None
    if not isinstance(attempts, list) or not all(isinstance(v, dict) for v in attempts):
        raise ValueError("Missing control attempts")
    air = [v for v in attempts if "radiant" not in v and "minute_reference" not in v]
    selected = study.get("selected")
    if (
        type(selected) is not int
        or not 0 <= selected < len(air)
        or air != attempts[: len(air)]
        or (len(air) < len(attempts) and "radiant" not in study)
    ):
        raise ValueError("A water trial cannot replace the installed system")
    return study if "radiant" not in study else dict(study, attempts=air)


def selected_air(study):
    air = air_trials(study)
    return air["attempts"][air["selected"]]


def triggers(trials):
    return [
        t["index"]
        for t in trials
        if any(t["results"][mode]["failed_h"] for mode in MODES)
    ]


def comparisons(cfg):
    return cfg.get("trials", []) + cfg.get("refinement", {}).get("trials", [])


def _index(value, expected):
    if type(value) is not int or value != expected:
        raise ValueError("Water trial index or baseline differs from the control study")


def _retry_sources(main, retry):
    steps = zone_steps({"simulation": {"zone_timesteps_per_hour": retry["original_steps"]}})
    failed = triggers(main)
    if failed != retry["failed"] or any(type(i) is not int for i in retry["failed"]):
        raise ValueError("Changed list of imbalanced water trials")
    if not failed or steps == 60:
        if retry["reference"] is not None or retry["trials"]:
            raise ValueError("Unexpected minute reference")
        return []
    sources = [t for t in main if t["index"] in failed]
    if len(sources) != len(retry["trials"]):
        raise ValueError("Incomplete minute repeats")
    return sources


def _match(slot, trial, index):
    _index(trial["index"], index)
    point = slot["radiant"]
    if "minute_reference" in slot or point["key"] != trial["zone"]:
        raise ValueError("Changed room for water trial")
    for key, value in trial.get("option", {}).items():
        if point[key] != value:
            raise ValueError("Changed water trial option")
    for mode in MODES:
        hours = trial["results"][mode]["failed_h"]
        if type(hours) is not int or hours < 0:
            raise ValueError("Invalid receiver balance count")


def checked(study):
    """Bind each reported row to exactly one proposal, in simulation order."""
    air = air_trials(study)
    if "radiant" not in study:
        return []
    cfg = study["radiant"]
    attempts = study["attempts"]
    i = len(air["attempts"])
    try:
        if cfg["installed"] is not False:
            raise ValueError("Unexpected radiant installation")
        _index(cfg["baseline"], study["selected"])
        main = cfg["trials"]
        for trial in main:
            if "original" in trial:
                raise ValueError("Original comparison marked as a retry")
            _match(attempts[i], trial, i)
            i += 1
        if "refinement" in cfg:
            retry = cfg["refinement"]
            sources = _retry_sources(main, retry)
            if sources:
                _index(retry["reference"], i)
                _index(attempts[i]["minute_reference"], study["selected"])
                if "radiant" in attempts[i]:
                    raise ValueError("Minute reference includes a water trial")
                i += 1
            for old, trial in zip(sources, retry["trials"], strict=True):
                _index(trial["original"], old["index"])
                _match(attempts[i], trial, i)
                if (
                    old["zone"] != trial["zone"]
                    or old["option"] != trial["option"]
                    or attempts[old["index"]]["radiant"] != attempts[i]["radiant"]
                ):
                    raise ValueError("Minute repeat changed the water proposal")
                i += 1
        if i != len(attempts):
            raise ValueError("Unreported control attempts")
        return comparisons(cfg)
    except (AttributeError, IndexError, KeyError, TypeError) as error:
        raise ValueError("Incomplete water trial record") from error
