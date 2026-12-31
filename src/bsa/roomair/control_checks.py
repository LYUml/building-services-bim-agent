"""Compare room comfort, sensitivity and unmet hours across both rating modes."""

from hashlib import sha256
import json

MODES = ("base", "near_rating")


def target_keys(reports):
    targets = set()
    for mode in MODES:
        for k, z in reports[mode]["zones"].items():
            if "comfort_hours" in reports[mode] and not z["unmet_pass"]:
                targets.add(k)
            for condition in ("comfort", "sensitivity"):
                if z[condition]["status"] != "pass":
                    targets.add(k)
    return sorted(targets)


def room_checks(was, z):
    failures = []
    for condition in ("comfort", "sensitivity"):
        value = z[condition]
        if (
            value["status"] != "pass"
            or value["unavailable_hours"]
            or value["inside_hours"] < was[condition]["inside_hours"]
        ):
            failures.append(condition)
    if not z["unmet_pass"] or any(
        z[t] > was[t] + 1e-7 for t in ("unmet_heating_h", "unmet_cooling_h")
    ):
        failures.append("unmet hours")
    return failures


def startup_check(before, after, mode):
    if before.keys() != after.keys():
        raise ValueError("Missing preheat coil comparison")
    return [
        f"{mode} {k} heating and cooling"
        for k, a in before.items()
        if any(after[k][key] > a[key] for key in ("mixed_h", "year_mixed_h"))
    ]


def step_check(before, after, mode):
    if before.keys() != after.keys():
        raise ValueError("Missing HVAC step comparison")
    return [
        f"{mode} {k} same-step heating and cooling"
        for k, q in after.items()
        if q["same_step_count"] > before[k]["same_step_count"]
        or q["same_step_h"] > before[k]["same_step_h"]
        or any(
            q[x] > before[k][x] + 1e-8
            for x in ("heating_overlap_kwh", "cooling_overlap_kwh")
        )
    ]


def signature(case):
    text = json.dumps(case["occupied_states"], sort_keys=True, separators=(",", ":"))
    return sha256(text.encode("ascii")).hexdigest()
