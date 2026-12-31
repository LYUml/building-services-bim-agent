"""Check the effective COP source and convert delivered heat to site electricity."""

import math


def validate(s):
    if "electricity_basis" not in s:
        return
    rule = s["electricity_basis"]
    if (
        not isinstance(rule, dict)
        or set(rule) != {"method", "source", "heating_cop", "cooling_cop"}
        or rule["method"] != "constant_effective_cop"
        or not isinstance(rule["source"], str)
        or not rule["source"].isascii()
        or not rule["source"].isprintable()
        or not rule["source"].strip()
        or len(rule["source"]) > 125
        or any(
            type(v) not in (float, int) or not math.isfinite(v) or v <= 0
            for v in (rule["heating_cop"], rule["cooling_cop"])
        )
    ):
        raise ValueError(
            "Provide explicit positive effective COP values and their source"
        )


def service(thermal_heat, thermal_cool, heating_cop, cooling_cop, fans, resistance=0):
    """Fans and resistance electricity enter once, outside the compressor COP."""
    return thermal_cool / cooling_cop + thermal_heat / heating_cop + resistance + fans
