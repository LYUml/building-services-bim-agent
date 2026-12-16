"""Condensate produced at wet coils. Assumes immediate removal to a trap.
Pan storage, re-evaporation and downstream drainage require separate review.
"""

import numpy as np


def bind(dev, plan):
    tag = dev["tag"]
    group = plan.get("service_design", {}).get("groups", {}).get(tag, {}).get("drain")
    if group is None:
        return
    target = group["target"]
    check = plan["pipe_checks"][target]
    mark = group["C"]["mark"]
    pipe = plan["services"]["pipes"][mark]
    if (
        check["mark"] != mark
        or pipe["a"] != tag
        or pipe["b"] != target
        or pipe["service"] != "C"
        or check["grade"] + 1e-8 < group["grade"]
    ):
        raise ValueError("Unbound gravity branch at " + tag)
    dev["drain"] = dict(
        mark=mark,
        target=target,
        density_kg_m3=group["density_kg_m3"],
        half_full_lph=check["half_full_lph"],
        duty_lph=check["duty_lph"],
    )


def summary(dev, series, on, peak, latent, correction, minimum):
    """Hourly and short-step checks. Convert to litres only for a defined line."""
    tag = dev["tag"]
    if (
        not np.isfinite(series).all()
        or np.any(series < 0)
        or np.any(series[~on])
        or not series.max() <= peak + 1e-10
        or not 0 <= peak <= dev["latent_w"] / (2501000 + 1860 * minimum) + 1e-10
        or np.any(series * (2501000 + 1860 * minimum) > latent + 1e-5)
        or not np.isfinite(correction).all()
        or np.any(np.abs(2501000 * series + correction - latent) > 1e-5)
    ):
        raise ValueError("Check coil water and latent heat at " + tag)
    rate = peak * 3600
    row = dict(kg=float(series.sum() * 3600), peak_kg_h=rate, connected="drain" in dev)
    if row["connected"]:
        line = dev["drain"]
        load = rate * 1000 / line["density_kg_m3"]
        if load > min(line["duty_lph"], line["half_full_lph"]) + 1e-6:
            raise ValueError("Recheck drain capacity at " + tag)
        row["peak_lph"] = load
    return row
