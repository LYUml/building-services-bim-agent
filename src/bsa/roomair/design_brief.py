"""Validate sourced room duties and authorised options before reading a building."""

import math

from bsa.split_system import sanitary_inputs, ventilation_duty
from bsa.unit_selection import winter
from . import control_options, electricity_basis, product_specs
from .occupancy_schedule import validate_hours
from .simulation_time import zone_steps


def validate(b):
    zone_steps(b)
    product_specs.validate(b)
    winter.validate(b)
    electricity_basis.validate(b.get("simulation", {}))
    if "sanitary_exhaust" in (b.get("split") or {}):
        sanitary_inputs.validate(b)
    if "balanced_ventilation" in (b.get("split") or {}):
        ventilation_duty.parameters(b)
    if "operating_hours" in b.get("simulation", {}):
        validate_hours(b["simulation"])
        if "room_program" not in b:
            raise ValueError(
                "Scheduled outdoor air requires an explicit room programme"
            )
    if "_ventilation_pa" in b:
        raise ValueError("Fan pressure decisions belong to the verified plan")
    if "_room_cool_c" in b:
        raise ValueError("Cooling decisions belong to the verified plan")
    if "_room_heat_c" in b or "_preheat" in b:
        raise ValueError("Heating decisions belong to the verified plan")
    if "control_study" in b:
        control_options.validate(b)
    if "room_program" in b:
        gains = b["simulation"]["light_w_m2"] + b["simulation"]["equipment_w_m2"]
        if (
            not math.isclose(b["loads"]["internal_w_m2"], gains)
            or b["loads"]["latent_w_m2"] != 0
        ):
            raise ValueError(
                "Use only lights and equipment in internal_w_m2 and zero latent_w_m2 with explicit people"
            )
    product_specs.catalogue(b)
    loads = b["loads"]
    if (
        not all(
            type(loads[key]) in (int, float) and math.isfinite(loads[key])
            for key in ("margin", "cool_c", "heat_c")
        )
        or loads["margin"] < 1
        or loads["cool_c"] <= loads["heat_c"]
    ):
        raise ValueError("Check load criteria")
