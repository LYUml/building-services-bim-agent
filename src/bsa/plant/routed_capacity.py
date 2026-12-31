"""Recover occupied supply limits with authorised, interchangeable outdoor units.

Hold controls and airflow fixed. The search changes neither cabinet nor pipe
kit. Every change is rebuilt, then checked on both thermal boundaries.
"""

from copy import deepcopy
import math
import re

from . import design_fields
from bsa.issue_files import save
from .wenta import number

DUTIES = ("cooling_w", "heating_w")
TOL = 1e-7


def validate(spec, key, group):
    cfg = group["reselection"]
    design_fields.fields(
        cfg, "basis source net_at_runs same_installation allowance_h options"
    )
    number(cfg["allowance_h"], "supply limit hours")
    options = cfg["options"]
    if (
        "simulation" not in spec
        or "exterior" not in spec
        or cfg["basis"] not in ("assumption", "brief")
        or not isinstance(cfg["source"], str)
        or not cfg["source"].strip()
        or not cfg["source"].isprintable()
        or cfg["same_installation"] is not True
        or cfg["net_at_runs"] is not True
        or cfg["allowance_h"] > 365 * len(spec["simulation"]["awake_hours"])
        or not isinstance(options, list)
        or not 1 <= len(options) <= 3
    ):
        raise ValueError(
            "Specify approved net outdoor ratings and matching installation " + key
        )
    sound = spec["exterior"]["powers_dba"]["outdoor"]
    original = group["dx"]["selection"]
    if not isinstance(original, str) or not original.strip() or "  " in original:
        raise ValueError("Supply an unambiguous initial unit name " + key)
    seen = {original.casefold()}
    prev = group
    for item in options:
        design_fields.fields(item, "selection cooling_w heating_w")
        name = item["selection"]
        for k in DUTIES:
            number(item[k], k, positive=True)
        if (
            not isinstance(name, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,22}", name)
            or name != name.strip()
            or "  " in name
            or name.casefold() in seen
            or original not in sound
            or sound.get(name) != sound[original]
            or any(item[k] < prev[k] for k in DUTIES)
            or all(item[k] == prev[k] for k in DUTIES)
        ):
            raise ValueError(
                "Supply distinct increasing options with common sound power " + key
            )
        seen.add(name.casefold())
        prev = item


def product(group, name):
    if name == group["dx"]["selection"]:
        return group
    cfg = group.get("reselection", {})
    for item in cfg.get("options", ()):
        if item["selection"] == name:
            dx = dict(
                group["dx"], selection=name, source=cfg["source"], basis=cfg["basis"]
            )
            return dict(group, dx=dx, **{k: item[k] for k in DUTIES})
    raise ValueError("Unapproved replacement outdoor unit " + str(name))


def starting_pair(group, required, tag):
    """Start annual trials at the first allowed pair that covers both peaks."""
    for option in (group, *group.get("reselection", {}).get("options", ())):
        if all(option[k] >= required[k] for k in DUTIES):
            return group if option is group else product(group, option["selection"])
    raise ValueError(
        f"Check outdoor unit capacity at {tag}. Required with reserve "
        f"{required['cooling_w']:.2f} W cooling and {required['heating_w']:.2f} W heating"
    )


def choices(plan):
    study = plan["room_layout"]
    return {
        key: plan["service_design"]["groups"][study["issued"][key]["unit"]]["dx"][
            "selection"
        ]
        for key, group in study["brief"].get("plant", {}).items()
        if "reselection" in group
    }


def affected(cases, key, allowance):
    return [
        row
        for entry in cases.values()
        if (row := entry["result"]["rooms"][key]["units"]["Local"])[
            "occupied_limited_h"
        ]
        > allowance + TOL
    ]


def step(plan, annual):
    study = plan["room_layout"]
    spec = study["brief"]
    changes = {}
    for key, name in choices(plan).items():
        group = spec["plant"][key]
        cfg = group["reselection"]
        rows = affected(annual["combined"], key, cfg["allowance_h"])
        if not rows:
            continue
        if key in annual["protected"]:
            raise ValueError("Occupied supply limit in protected room " + key)
        (cabinet,) = [
            u
            for u in spec["units"]
            if u["selection"] == study["issued"][key]["selection"]
        ]
        current = product(group, name)
        # A supply miss alone does not prove a capacity shortfall. Require
        # saturation and headroom at the paired indoor unit before any trial.
        binding = [
            k
            for k in DUTIES
            if current[k] < cabinet[k]
            and any(
                math.isclose(row["peak"][k], current[k], abs_tol=0.1, rel_tol=0)
                for row in rows
            )
        ]
        for item in cfg["options"]:
            if any(item[k] > current[k] for k in binding):
                changes[key] = item["selection"]
                break
        else:
            raise ValueError(
                "No further approved outdoor capacity for occupied supply limit " + key
            )
    return changes


def substitute(source, study, changes):
    candidate = deepcopy(source)
    revised = deepcopy(study)
    for key, name in changes.items():
        group = product(study["brief"]["plant"][key], name)
        tag = study["issued"][key]["unit"]
        candidate["services"][tag]["dx"].update(
            {k: group["dx"][k] for k in ("basis", "source", "selection")}
        )
        revised["rooms"][key]["plant_choice"]["upgrade"] = name
    del revised["issued"]
    return candidate, revised


def guard(previous, combined, changes):
    for case, entry in combined.items():
        for key, room in entry["result"]["rooms"].items():
            before = previous[case]["result"]["rooms"][key]
            if (
                set(room["issues"]) - set(before["issues"])
                or room["unmet_h"] > before["unmet_h"] + TOL
                or room["units"]["Local"]["occupied_limited_h"]
                > before["units"]["Local"]["occupied_limited_h"] + TOL
            ):
                raise ValueError("Outdoor option degrades room performance " + key)

    def worst(results, key):
        return max(
            e["result"]["rooms"][key]["units"]["Local"]["occupied_limited_h"]
            for e in results.values()
        )

    for key in changes:
        if not worst(combined, key) < worst(previous, key) - TOL:
            raise ValueError(
                "No demonstrated reduction in occupied supply limits " + key
            )


def recover(out, source, study, plan, annual, refit, simulate):
    """Return a new issue only if every authorised room meets its own limit."""
    if not choices(plan):
        return source, study, plan
    history = annual["capacity_trials"] = []
    root = out / "annual"
    combined = annual["combined"]
    try:
        while changes := step(plan, annual):
            earlier = annual["combined"]
            history.append(dict(products=choices(plan), changes=changes, cases=earlier))
            (root / "combined").rename(root / f"capacity-{len(history) - 1}")
            source, study = substitute(source, study, changes)
            fresh = refit(source, study)
            if "facade_recovery" in plan:
                fresh["facade_recovery"] = plan["facade_recovery"]
            if fresh["services"]["pipes"] != plan["services"]["pipes"]:
                raise ValueError("Changed pipe installation requires a new layout")
            combined = simulate(fresh)
            guard(earlier, combined, changes)
            annual["combined"] = combined
            plan = fresh
    except Exception as exc:
        save(
            out / "capacity-hold.json",
            dict(
                reason=str(exc),
                trials=history,
                controls=annual["controls"],
                last_completed=combined,
                design_accepted=False,
            ),
        )
        raise
    return source, study, plan
