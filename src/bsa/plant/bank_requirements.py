"""Validate the shared-air brief before selecting an annual model."""

from bsa.roomair import occupancy_schedule, simulation_time
from . import bank_history, bank_trim
from .wenta import number


def validate(b):
    s = b["simulation"]
    bank_history.enabled(s)
    for name in ("station", "notes"):
        if not isinstance(s[name], str) or not s[name].strip():
            raise ValueError("Identify climate and control assumptions")
    occupancy_schedule.validate_hours(s)
    for name in (
        "shgc",
        "base_cooling_cop",
        "base_heating_cop",
        "met",
        "pmv_limit",
        "ppd_limit",
        "comfort_fraction",
    ):
        number(s[name], name, positive=True)
    for name in (
        "light_w_m2",
        "equipment_w_m2",
        "gain_fraction_off",
        "vr_ms",
        "sensitivity_ms",
        "summer_clo",
        "winter_clo",
        "unmet_h_limit",
    ):
        number(s[name], name)
    p = b["loads"]
    a = b["shared_air"]
    if (
        max(s["shgc"], s["comfort_fraction"], s["gain_fraction_off"]) > 1
        or s["ppd_limit"] > 100
        or abs(s["light_w_m2"] + s["equipment_w_m2"] - p["internal_w_m2"]) > 1e-5
        or p["latent_w_m2"] != 0
        or p["heat_c"] >= p["cool_c"]
        or min(a["design_supply_c"]) < 6
        or a["heat_supply_c"] > 55
    ):
        raise ValueError("Review gain split, thermostat band and project thresholds")
    if "electric_trim" in a:
        spec = a["electric_trim"]
        bank_trim.validate(spec)
        if not a["heat_supply_c"] <= spec["max_outlet_c"] <= 55:
            raise ValueError("Outside electric reheat temperature limits")
    simulation_time.zone_steps(b)
