"""Compare room comfort, sensitivity and unmet hours across both rating modes."""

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
