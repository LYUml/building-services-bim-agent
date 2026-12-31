"""Validate pre-occupancy hours and enumerate only authorised heating setpoints."""

import math


def validate(b):
    cfg = b["control_study"].get("preheat")
    s = b["simulation"]
    if not isinstance(cfg, dict) or set(cfg) - {"refine_step_c"} != {
        "hours_ending",
        "heating_c",
        "max_extra_peak_kw",
    }:
        raise ValueError("Specify preheat hours, temperatures and peak allowance")
    if "operating_hours" not in s or "electricity_basis" not in s:
        raise ValueError(
            "Preheat requires scheduled operation and the project electricity basis"
        )
    hours = cfg["hours_ending"]
    if (
        not isinstance(hours, list)
        or not hours
        or any(type(t) is not int for t in hours)
        or not set(hours) <= set(s["operating_hours"])
        or hours != list(range(hours[0], min(s["awake_hours"])))
    ):
        raise ValueError(
            "Preheat hours must end at first occupancy within the operating period"
        )
    values = cfg["heating_c"]
    extra = cfg["max_extra_peak_kw"]
    if (
        not isinstance(values, list)
        or not 1 <= len(values) <= 6
        or any(
            type(t) not in (int, float) or not math.isfinite(t)
            for t in [*values, extra]
        )
        or len(set(values)) != len(values)
        or extra < 0
        or any(
            not b["loads"]["heat_c"] < t < b["loads"]["cool_c"] or round(t, 2) != t
            for t in values
        )
    ):
        raise ValueError("Check preheat choices, cooling limit and peak allowance")
    if "refine_step_c" in cfg:
        choices(b)


def choices(b):
    """Keep explicit points. Add only steps authorised from the usual setpoint."""
    control = b["control_study"]
    cfg = control["preheat"]
    values = sorted(cfg["heating_c"])
    if "refine_step_c" not in cfg:
        return values
    step = cfg["refine_step_c"]
    base = b["loads"]["heat_c"]
    if (
        not isinstance(control["heating_c"], list)
        or type(step) not in (int, float)
        or not 0.01 <= step < max(values) - base
        or round(step, 2) != step
        or round(base, 2) != base
    ):
        raise ValueError("Invalid preheat refinement step")
    first = round(base * 100)
    end = round(max(values) * 100)
    inc = round(step * 100)
    if len(range(first + inc, end, inc)) > 5:
        raise ValueError("Too many preheat refinements")
    more = sorted({v / 100 for v in range(first + inc, end, inc)} - set(values))
    if not more or len(more) + len(values) + len(control["heating_c"]) > 6:
        raise ValueError("Authorise up to six distinct preheat and heating choices")
    return values + more
