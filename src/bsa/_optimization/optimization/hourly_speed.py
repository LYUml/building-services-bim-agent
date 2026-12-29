"""Exact adverse choices between the two stated air speeds in each awake room-hour."""

from bisect import bisect_left
from collections import Counter
from types import SimpleNamespace

from .comfort_history import states
from .policy import number


UNITS = {
    "worst_hourly_speed_discomfort_h": "h",
    "min_hourly_speed_comfort_fraction": "1",
    "hourly_speed_allowance_h": "h",
}


def summarize(primary, sensitivity, allowed):
    """Use aligned states. Missing results count as deficits under the corresponding speed."""
    counts = Counter(zip(primary, sensitivity, strict=True))
    if not primary or any(a not in "PCW?" or b not in "PCW?" for a, b in counts):
        raise ValueError("Invalid hourly comfort states")
    hours = len(primary)
    both_pass = counts["P", "P"]
    primary_loss = hours - primary.count("P")
    alternate_loss = hours - sensitivity.count("P")
    worst = hours - both_pass
    # Each switch can add at most one failure. The adverse assignment can use all
    # primary-only passes first, then stop. The budget is independent in each room.
    spare = allowed - primary_loss
    return dict(
        primary_deficit_h=primary_loss, sensitivity_deficit_h=alternate_loss,
        both_fail_h=primary_loss + alternate_loss - worst,
        additional_at_sensitivity_h=worst - primary_loss, worst_deficit_h=worst,
        comfort_fraction=both_pass / hours,
        allowance_h=hours if worst <= allowed else spare,
    )


def thresholds(hours, fraction):
    # Match the original fraction comparison exactly, including threshold equality.
    number(fraction, "comfort fraction", positive=True)
    if fraction > 1 or type(hours) is not int or hours < 1:
        raise ValueError("Invalid awake period or comfort fraction")
    return hours - bisect_left(range(hours + 1), fraction, key=lambda n: n / hours)


def totals(zones):
    return dict(
        worst_hourly_speed_discomfort_h=sum(z["worst_deficit_h"] for z in zones.values()),
        min_hourly_speed_comfort_fraction=min(z["comfort_fraction"] for z in zones.values()),
        hourly_speed_allowance_h=min(z["allowance_h"] for z in zones.values()),
    )


def augment(saved, domain, locate, cache):
    """Use the same histories and inputs as the static comfort metrics."""
    if UNITS.keys() & saved["units"].keys():
        raise ValueError("Conflicting derived hourly speed metric")
    rows, profiles = [], {}
    for row in saved["candidates"]:
        uid = row["id"]
        basis, recorded = cache[uid]
        hours = basis["awake_h"]
        fraction = basis["simulation"]["comfort_fraction"]
        allowed = thresholds(hours, fraction)
        zones = {}
        for zone, primary, sensitivity in states(locate(uid), basis):
            if len(primary) != hours or zone in zones:
                raise ValueError("Incorrect hourly comfort coverage")
            info = summarize(primary, sensitivity, allowed)
            if (info["primary_deficit_h"] != recorded[zone]["primary"]
                    or info["sensitivity_deficit_h"] != recorded[zone]["sensitivity"]):
                raise ValueError("Hourly deficits differ from recorded discomfort")
            zones[zone] = info
        if zones.keys() != recorded.keys():
            raise ValueError("Missing hourly comfort zones")
        profiles[uid] = zones
        rows.append(dict(row, metrics={**row["metrics"], **totals(zones)}))
    units = {**saved["units"], **UNITS}
    scope = SimpleNamespace(variables=domain.variables, baseline=domain.baseline, units=units)
    evidence = dict(
        assumption="Each room and awake hour may independently take either speed. Temperatures and electricity stay fixed.",
        speed_ms=basis["speed_ms"], awake_h_per_room=hours, comfort_target=fraction,
        maximum_deficit_h_per_room=allowed, evaluated_profiles=len(profiles),
        allowance="Largest number of sensitivity hours per room preserving the target under any assignment. "
                  "A negative value means the primary case already misses the target by that many hours.",
    )
    return dict(saved, candidates=rows, units=units), scope, evidence, profiles
