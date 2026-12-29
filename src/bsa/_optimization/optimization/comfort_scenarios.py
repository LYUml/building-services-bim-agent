"""Two static occupied-zone air speeds, evaluated on the same temperature histories."""

from types import SimpleNamespace

from .room_limits import read_rooms


# An optional decision can request these objectives or bounds. The original
# study and its Pareto front always retain their native metric vocabulary.
METRICS = {
    "sensitivity_discomfort_h": "room-hours outside or unavailable at the sensitivity speed",
    "worst_common_speed_discomfort_h": "larger building total for one common speed",
    "worst_independent_speed_discomfort_h": "sum of larger room deficits with independent speeds",
}


def requested(preferences, metrics=METRICS):
    if not isinstance(preferences, dict):
        return False
    goals = preferences.get("objectives")
    constraints = preferences.get("additional_constraints")
    if isinstance(goals, dict) and goals.keys() & metrics.keys():
        return True
    return isinstance(constraints, list) and any(
        isinstance(c, dict) and isinstance(c.get("metric"), str) and c["metric"] in metrics for c in constraints
    )


def totals(rooms):
    primary = sum(z["primary"] for z in rooms.values())
    alternate = sum(z["sensitivity"] for z in rooms.values())
    return dict(
        sensitivity_discomfort_h=alternate,
        worst_common_speed_discomfort_h=max(primary, alternate),
        worst_independent_speed_discomfort_h=sum(max(z["primary"], z["sensitivity"]) for z in rooms.values()),
    )


def augment(saved, domain, locate, cache):
    """Use integer zone deficits from the checked evidence. Never change the original observations."""
    if saved["evaluator"] != "roomair" or METRICS.keys() & saved["units"].keys():
        raise ValueError("Expected a roomair study without conflicting derived comfort metric names")
    rows, basis = [], None
    for row in saved["candidates"]:
        uid = row["id"]
        if uid not in cache:
            cache[uid] = read_rooms(locate(uid), row)
        scope, rooms = cache[uid]
        if basis is None:
            basis = scope
        if basis != scope:
            raise ValueError("Different room assignments or air speed cases across observations")
        rows.append(dict(row, metrics={**row["metrics"], **totals(rooms)}))
    units = {**saved["units"], **dict.fromkeys(METRICS, "h")}
    expanded = SimpleNamespace(variables=domain.variables, baseline=domain.baseline, units=units)
    evidence = dict(
        speed_ms=basis["speed_ms"], rooms=basis["rooms"], awake_h_per_room=basis["awake_h"], metrics=METRICS,
        assumption="One speed for the full year in each room. No hourly switching or probabilistic weighting.",
    )
    return dict(saved, candidates=rows, units=units), expanded, evidence
