"""Validate envelope simulation assumptions and required machine ratings."""

import re

from bsa.roomair import occupancy_schedule, simulation_time
from . import routed_intake, routed_moisture
from .design_fields import fields
from .wenta import number

CASES = ("declared", "outdoors")
RATINGS = {
    "Cooling": "cooling_w",
    "Sensible": "sensible_w",
    "Latent": "latent_w",
    "Heating": "heating_w",
}


def validate(spec):
    s = spec["simulation"]
    fields(
        s,
        "station notes epw_sha256 zone_timesteps_per_hour shgc light_w_m2 equipment_w_m2 gain_fraction_off awake_hours operating_hours met summer_clo winter_clo vr_ms sensitivity_ms pmv_limit ppd_limit comfort_fraction unmet_h_limit base_heating_cop base_cooling_cop min_coil_c max_coil_c outdoor_w filter targets",
        "humidity intake_coils",
    )
    if not {"thermal", "fan_control"} <= spec.keys():
        raise ValueError("Annual design requires room exposure and fan selections")
    if (
        not all(isinstance(s[k], str) and s[k].strip() for k in ("station", "notes"))
        or not isinstance(s["epw_sha256"], str)
        or not re.fullmatch("[0-9a-f]{64}", s["epw_sha256"])
        or spec.get("exterior", s)["epw_sha256"] != s["epw_sha256"]
        or s["filter"] not in ("loaded", "clean")
    ):
        raise ValueError("Identify one station, fan condition and control assumptions")
    occupancy_schedule.validate_hours(s)
    check_targets(s["targets"], spec["thermal"])

    routed_moisture.validate(spec)
    routed_intake.validate(spec)
    for k in set(s) - {
        "notes",
        "station",
        "epw_sha256",
        "awake_hours",
        "operating_hours",
        "filter",
        "targets",
        "humidity",
        "intake_coils",
    }:
        number(
            s[k],
            k,
            positive=k
            not in {
                "gain_fraction_off",
                "light_w_m2",
                "equipment_w_m2",
                "unmet_h_limit",
                "summer_clo",
                "winter_clo",
                "vr_ms",
                "sensitivity_ms",
            },
        )
    cfg = spec["thermal"]
    if (
        simulation_time.zone_steps(spec) < 4
        or s["vr_ms"] == s["sensitivity_ms"]
        or max(s["gain_fraction_off"], s["shgc"], s["comfort_fraction"]) > 1
        or s["ppd_limit"] > 100
        or not 0.004 <= s["outdoor_w"] <= 0.02
        or not 6
        <= s["min_coil_c"]
        < cfg["heat_c"]
        < cfg["cool_c"]
        < s["max_coil_c"]
        <= 55
        or any(cfg[k] * 0.17 >= 1 for k in ("wall", "roof", "base"))
    ):
        raise ValueError(
            "Check simulation resolution, envelope, operating band and comfort tests"
        )
    for k, t in spec["loads"].items():
        if (
            t["base_fraction"] not in (0, 1)
            or t["roof_fraction"] not in (0, 1)
            or t["fixed_sensible_w"]
            or abs(t["sensible_w_m2"] - s["light_w_m2"] - s["equipment_w_m2"]) > 1e-6
        ):
            raise ValueError(
                "Annual model requires whole caps and matched area gains in " + k
            )


def check_targets(targets, cfg):
    if not isinstance(targets, list) or not 1 <= len(targets) <= 6:
        raise ValueError("Specify one to six seasonal target pairs")
    for i, t in enumerate(targets):
        fields(t, "summer winter", "dry_rh")
        if t in targets[:i] or any(
            type(v) not in (int, float)
            or not cfg["heat_c"] < v < cfg["cool_c"]
            or round(v, 2) != v
            for v in (t["summer"], t["winter"])
        ):
            raise ValueError(
                "Distinct target pairs strictly inside the thermostat band required"
            )
