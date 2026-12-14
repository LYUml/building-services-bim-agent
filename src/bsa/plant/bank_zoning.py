"""Recover the preceding service groups with individually sized terminal heat."""

from copy import deepcopy

from . import bank_season, bank_trim


def heat_balance(hot, rows, assisted, air):
    """Find a common inlet and bounded positive lifts for simultaneous heat requests."""
    spec = air["electric_trim"]
    bank_trim.validate(spec)
    if not assisted or not assisted <= rows.keys() or rows.keys() != hot.keys():
        raise ValueError("Missing shared heater duties")
    capacity = {
        k: air["rho"] * air["cp"] * r["flow_lps"] / 1000 for k, r in rows.items()
    }
    installed = {
        k: rows[k]["count"] * spec["each_w"] if k in assisted else 0 for k in rows
    }
    # An unheated branch requires the full inlet temperature. The coldest
    # request sets the upper bound before any room would be overheated.
    lowest = min(hot.values())
    residual = max(t - installed[k] / capacity[k] for k, t in hot.items())
    common = (lowest + max(lowest, residual)) / 2
    if common > air["heat_supply_c"] or common > spec["max_outlet_c"]:
        raise ValueError("Shared heat supply limit")
    outlet = {
        k: min(
            spec["max_outlet_c"], common + installed[k] / capacity[k], max(common, t)
        )
        for k, t in hot.items()
    }
    deviation = max(abs(outlet[k] - t) for k, t in hot.items())
    if deviation > air["peak_tolerance_k"] + 1e-7:
        raise ValueError("Local heat cannot recover common supply range")
    return dict(
        supply_c=common,
        deviation_k=deviation,
        room_c={k: air["heat_c"] + outlet[k] - t for k, t in hot.items()},
        branch_w={k: (outlet[k] - common) * capacity[k] for k in sorted(assisted)},
        outlet_c=outlet,
    )


def assignment(before, current):
    """Bind by source identity, never by the numbering of a regenerated layout."""
    old, new = before["rooms"], current["rooms"]
    if old.keys() != new.keys():
        raise ValueError("Different rooms in prior zone assignment")
    changed = {g for g, r in old.items() if r["requirements"] != new[g]["requirements"]}
    affected = {old[g]["unit"] for g in changed}
    support = sorted(
        new[g]["key"]
        for g, r in old.items()
        if g not in changed
        and r["unit"] in affected
        and r["control"]["reset"] == "warmest"
        and r["control"]["trim"] is None
    )
    if not support:
        return None
    return dict(
        owners={new[g]["key"]: r["unit"] for g, r in old.items()}, assist=support
    )


def seasonal(plan, baseline, folder, simulation, keys):
    """Change only new branch settings if SQL shows opposite seasonal failures."""
    if simulation["summer_clo"] >= simulation["winter_clo"]:
        return
    # Existing schedules must survive this trial, including on the same bank.
    update = bank_season.propose(plan, baseline, folder, simulation)
    if not update:
        return
    _, measured = update
    evidence = {k: v for k, v in measured.items() if k in keys}
    if not evidence:
        return
    for name, summer in (("season", 0.85), ("reserve", 0.95), ("band", 1.0)):
        revised = deepcopy(plan)
        for unit in revised["banks"]:
            for k in unit["rooms"]:
                if k in evidence:
                    unit.setdefault("seasonal_trim", {})[k] = dict(
                        winter=0.15, summer=summer
                    )
            bank_season.validate(unit)
        yield name, revised, evidence


def targeted(candidate, state, regressions, evidence):
    """Raise the summer request only on branches still losing occupied hours."""
    affected = {
        state["rooms"][r["guid"]]["key"]
        for r in regressions
        if set(r["worse"]).intersection({"comfort", "sensitivity"})
    }
    cold = affected.intersection(evidence)
    if not cold or cold == evidence.keys():
        return None
    result = deepcopy(candidate)
    for unit in result["banks"]:
        for k, settings in unit.get("seasonal_trim", {}).items():
            if k in cold:
                settings["summer"] = 0.95
        bank_season.validate(unit)
    return result
