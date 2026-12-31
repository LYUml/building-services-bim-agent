"""Gravity-drain design screen shared by sizing and reopened-inventory checks."""

import math

# Minimum drop per metre of horizontal run for this study.
MIN_GRADE = 0.01


def half_full_lph(bore_m, slope, manning_n):
    """Uniform half-full circular run, SI Manning coefficient. Excludes fittings."""
    if not all(
        type(x) in (int, float) and math.isfinite(x) and x > 0
        for x in (bore_m, slope, manning_n)
    ):
        raise ValueError("Invalid bore, slope or roughness")
    return (
        math.pi
        * bore_m**2
        / 8
        * (bore_m / 4) ** (2 / 3)
        * math.sqrt(slope)
        / manning_n
        * 3600000
    )
