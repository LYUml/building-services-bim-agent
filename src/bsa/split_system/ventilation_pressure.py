"""Select clean fan pressure for each balanced thermal zone at unchanged flow."""

from collections import defaultdict
from copy import deepcopy
import math

from bsa.plant import wenta
from . import hood_allowance


def validate(b):
    policy = b["control_study"]["ventilation_pressure"]
    if (
        "balanced_ventilation" not in b["split"]
        or not isinstance(policy, dict)
        or set(policy) != {"source", "basis", "minimum_pa", "trim_pa", "step_pa"}
        or policy["basis"] not in ("assumption", "project")
        or not isinstance(policy["source"], str)
        or not policy["source"].strip()
        or len(policy["source"]) > 124
        or not policy["source"].isascii()
        or not policy["source"].isprintable()
    ):
        raise ValueError("Specify pressure control authority and dedicated ventilation")
    for field in ("minimum_pa", "trim_pa", "step_pa"):
        wenta.number(policy[field], field, positive=True)
    if policy["step_pa"] < 0.01:
        raise ValueError("Check fan pressure resolution")


def limits(vent, policy, protected):
    """Group sanitary branches with their donor. Allow the full hood travel first."""
    tol = vent["noise"].get("hood_allowance", {}).get("travel_m", 0)
    grouped = defaultdict(dict)
    for mark, route in sorted(vent["circuits"].items()):
        entry = route["entry"]
        duty = route["duty"]
        extra = hood_allowance.spool(route, tol)["maximum_extra_pa"] if tol else 0
        path = wenta.number(duty["path_pa"], "fan path", positive=True)
        if (
            abs(path + duty["balance_pa"] - entry["fan_pa"]) > 1e-6
            or duty["margin_pa"] < -1e-7
        ):
            raise ValueError("Unverified fan path " + mark)
        grouped[entry["zone"]][mark] = path + extra
    result = {}
    for key, costs in grouped.items():
        runs = [vent["circuits"][k]["entry"] for k in costs]
        pressures = {e["fan_pa"] for e in runs}
        if (
            len(pressures) != 1
            or {e["code"] for e in runs} != {"S", "X"}
            or abs(sum(e["lps"] * (1 if e["code"] == "S" else -1) for e in runs))
            > 0.001
        ):
            raise ValueError("Unbalanced pressure group " + key)
        (full,) = pressures
        critical = max(costs, key=costs.get)
        step = policy["step_pa"]
        floor = max(policy["minimum_pa"], costs[critical] + policy["trim_pa"])
        lower = round(math.ceil(floor / step - 1e-10) * step, 8)
        reason = None
        if key in protected:
            reason = "Comfort or unmet time"
        elif lower >= full:
            reason = "Keep design pressure"
        result[key] = dict(
            index=critical,
            path_pa=costs[critical],
            initial_pa=full,
            proposed_pa=full if reason else lower,
            reason=reason,
        )
    return result


def reprice(vent, b, targets):
    """Re-evaluate the same paths and fans. Never move an opening to save fan power."""
    from bsa.plant import bank_exhaust
    from . import outdoor_air

    if not targets:
        return vent
    air, spec = outdoor_air.parameters(b)
    fans = {f["id"]: f for f in spec["fans"]}
    policy = b["control_study"]["ventilation_pressure"]
    options = limits(vent, policy, set())
    result = deepcopy(vent)
    if any(
        k not in options
        or v != options[k]["proposed_pa"]
        or v >= options[k]["initial_pa"]
        for k, v in targets.items()
    ):
        raise ValueError("Pressure differs from the index path")
    for route in result["circuits"].values():
        entry = route["entry"]
        zone = entry["zone"]
        if zone not in targets:
            continue
        entry["fan_pa"] = targets[zone]
        fan = fans[route["duty"]["fan"]]
        duty = bank_exhaust.evaluate(entry, route["network"], air, fan)
        route["duty"] = outdoor_air.operating_point(entry, duty, fan)
    allowance = result["noise"].get("hood_allowance")
    if allowance:
        allowance["spools"] = {
            k: hood_allowance.spool(c, allowance["travel_m"])
            for k, c in result["circuits"].items()
        }
        allowance["least_balance_pa"] = min(
            s["remaining_balance_pa"] for s in allowance["spools"].values()
        )
    return result


def guard(before, after, targets):
    """Retain existing failures and reject any new deficit, degradation or conflict."""
    from bsa.roomair.control_checks import MODES, room_checks
    from bsa.roomair import startup, coil_steps
    from collections import Counter

    blocked = {}
    overall = []
    for mode in MODES:
        a, q = before[mode], after[mode]
        if (
            a["zones"].keys() != q["zones"].keys()
            or a["hours"] != 8760
            or q["hours"] != 8760
            or a["solar_targets"] != q["solar_targets"]
            or a["shgc"] != q["shgc"]
        ):
            raise ValueError("Pressure comparison scope")
        if (
            not q["hvac_kwh"] < a["hvac_kwh"]
            or not q["hvac_peak_hour_kw"] <= a["hvac_peak_hour_kw"] + 1e-7
        ):
            overall.append(mode + " electricity or peak")
        if Counter(q["warnings"]) - Counter(a["warnings"]):
            overall.append(mode + " new warning")
        for name, checker in (("startup", startup), ("coil_steps", coil_steps)):
            if name in a or name in q:
                if name not in a or name not in q:
                    raise ValueError("Changed pressure trial evidence")
                overall.extend(checker.check(a[name], q[name], mode))
        for key, z in q["zones"].items():
            was = a["zones"][key]
            if key in targets:
                if room_checks(was, z):
                    blocked.setdefault(key, mode + " room regression")
            elif any(
                z[k]["inside_hours"] < was[k]["inside_hours"]
                or z[k]["unavailable_hours"] > was[k]["unavailable_hours"]
                for k in ("comfort", "sensitivity")
            ) or any(
                z[k] > was[k] + 1e-7 for k in ("unmet_heating_h", "unmet_cooling_h")
            ):
                overall.append(mode + " protected room " + key)
    return blocked, overall


def study(b, vent, records, results, chosen, selection, evaluate):
    from bsa.roomair.control_checks import target_keys
    from bsa.roomair import comfort_shift

    policy = b["control_study"]["ventilation_pressure"]
    before = results[chosen]
    options = limits(vent, policy, target_keys(before))
    expected = before["base"]["zones"]
    if set(options) != set(expected):
        raise ValueError("Missing pressure groups")
    proposed = {k: v["proposed_pa"] for k, v in options.items() if not v["reason"]}
    baseline = records[chosen]
    selected = chosen
    approved = {}
    attempts = []
    while proposed:
        trial = {
            k: baseline[k]
            for k in ("room_heat_c", "heating_c", "solar_targets", "preheat")
            if k in baseline
        }
        trial["fan_pa"] = proposed
        evaluate(trial, selection)
        if results[-1] is None:
            raise ValueError("Pressure check changed equipment selection")
        blocked, overall = guard(before, results[-1], proposed)
        if "hourly" in trial:
            # At constant volume, keep individual passing hours as well as totals.
            for mode, zones in trial["hourly"]["cases"].items():
                for key in proposed:
                    if comfort_shift.lost(zones[key]):
                        blocked.setdefault(key, mode + " lost occupied hours")
            overall.extend(comfort_shift.protect(trial["hourly"], proposed))
        # The original comfort gate remains visible even for unmodified rooms.
        if not blocked:
            for reason in trial["reasons"]:
                if reason not in baseline["reasons"] and reason not in overall:
                    overall.append(reason)
        n = len(records) - 1
        attempts.append(dict(index=n, blocked=blocked, reasons=overall))
        if blocked:
            proposed = {k: v for k, v in proposed.items() if k not in blocked}
            continue
        if not overall:
            approved = proposed
            selected = n
        break
    return selected, dict(
        policy=policy,
        baseline=chosen,
        options=options,
        trials=attempts,
        selected_pa=approved,
        field_verified=False,
    )
