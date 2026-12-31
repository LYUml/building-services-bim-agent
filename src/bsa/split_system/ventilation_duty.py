"""Design assumptions and clean and loaded operating points at a fixed airflow."""

import math

from bsa.plant import ventilation_inputs, wenta


def parameters(b):
    cfg = b["split"]["balanced_ventilation"]
    positive = {
        "max_pa_m",
        "minimum_weather_spacing_m",
        "minimum_discharge_spacing_m",
        "terminal_spacing_m",
        "opening_head_m",
        "opening_margin_m",
        "clearance_m",
        "kinematic_viscosity",
        "roughness_mm",
        "exit_k",
    }
    if (
        not isinstance(cfg, dict)
        or cfg.keys() - {"hood_tolerance_m"}
        != positive
        | {
            "source",
            "basis",
            "system",
            "velocity_ms",
            "fan_reserve_pa",
            "filter_loading",
        }
        or cfg["basis"] not in ("brief", "assumption")
        or "operating_hours" not in b.get("simulation", {})
        or "room_program" not in b
        or "scope" not in b.get("ifc", {})
        or not all(b["split"].get(k) is True for k in ("all_storeys", "whole_window"))
        or not isinstance(cfg["system"], dict)
        or "transfer_pa" in cfg["system"]
        or not isinstance(cfg["velocity_ms"], dict)
        or cfg["velocity_ms"].keys() != {"weather", "runout"}
    ):
        raise ValueError(
            "Direct ventilation requires a named IFC floor, schedules, window receivers and sourced fan and wall criteria"
        )
    for key in positive:
        wenta.number(cfg[key], key, positive=True)
    for key, value in cfg["velocity_ms"].items():
        wenta.number(value, key, positive=True)
    wenta.number(cfg["fan_reserve_pa"], "fan reserve")
    if "hood_tolerance_m" in cfg:
        wenta.number(cfg["hood_tolerance_m"], "hood tolerance", positive=True)
    for info in (cfg, cfg["system"], cfg["filter_loading"]):
        if (
            not isinstance(info, dict)
            or not isinstance(info.get("source"), str)
            or not info["source"].strip()
            or not info["source"].isprintable()
            or len(info["source"]) > 180
        ):
            raise ValueError("Supply ventilation sources and assumptions")
    air = dict(
        cfg,
        rho=b["loads"]["rho"],
        free_m=b["limits"]["free_m"],
        separate_exhaust=dict(system=dict(cfg["system"], transfer_pa=0)),
    )
    tolerance = air.get("hood_tolerance_m", 0)
    air["minimum_weather_spacing_m"] += 2 * tolerance
    air["minimum_discharge_spacing_m"] += tolerance
    ventilation_inputs.filter_loading(air)
    spec = ventilation_inputs.exhaust(air, balanced=True)
    if any(f["efficiency"] > 1 or f["size_m"] <= 0 for f in spec["fans"]):
        raise ValueError("Invalid fan efficiency or casing")
    return air, spec


def valid_margin(pa):
    """Allow only the existing 1e-7 Pa numerical tolerance at zero pressure."""
    return type(pa) in (int, float) and math.isfinite(pa) and pa >= -1e-7


def operating_point(entry, duty, fan):
    """Keep the specified pressure across both fans, including balance loss.

    Loaded pressure includes the same physical balance loss. The annual SQL
    contains the scheduled clean point only.
    """
    eta = wenta.number(entry["efficiency"], "specified fan efficiency", positive=True)
    if abs(eta - fan["efficiency"]) > 1e-9:
        raise ValueError("Fan efficiency differs from simulation")
    target = wenta.number(entry["fan_pa"], "fan pressure", positive=True)
    wenta.number(duty["required_pa"], "fan path", positive=True)
    wenta.number(duty["loaded_pa"], "loaded fan path", positive=True)
    trim = target - duty["required_pa"]
    margin = duty["margin_pa"] - trim
    if not valid_margin(trim) or not valid_margin(margin):
        raise ValueError("Fan cannot maintain specified pressure and reserve")
    q = wenta.number(entry["lps"], "fan flow", positive=True) * 0.001
    return dict(
        duty,
        path_pa=duty["required_pa"],
        balance_pa=trim,
        required_pa=target,
        loaded_pa=duty["loaded_pa"] + trim,
        margin_pa=margin,
        clean_w=wenta.power_w(q, target, fan["efficiency"]),
        loaded_w=wenta.power_w(q, duty["loaded_pa"] + trim, fan["efficiency"]),
    )


def validate_pressure(b):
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
