"""Zone design loads in W with explicit background and mechanical outdoor air."""

import math

from bsa.unit_selection.temperatures import cooling, sizing_heat

from . import outdoor_loads
from .room_use import design_gains, requirements


def duty(r, b, *, central_outdoor=False):
    params = b["loads"]
    a = r["net_area_m2"]
    gl = r["glass_m2"]
    ua = (
        (r["h"] * r["facade_m"] - gl) * params["wall"]
        + gl * params["glass"]
        + a * (r["base"] * params["base"] + r["roof"] * params["roof"])
    )
    m = a * r["h"] * outdoor_loads.background(b, r.get("key")) * params["rho"] / 3600
    ua += m * params["cp"]
    sens = (
        ua * (params["hot_c"] - cooling(r, b)) + a * params["internal_w_m2"] + gl * params["solar_glass_w_m2"]
    )
    wet = a * params["latent_w_m2"] + m * params["latent_heat"] * params["delta_w"]
    heat = ua * (sizing_heat(r, b) - params["cold_c"])
    evidence = {}
    if r.get("key") in b.get("_intake", {}).get("zones", {}):
        if central_outdoor or "room_program" in b:
            raise ValueError("Select one outdoor-air model per room")
        gains = outdoor_loads.design(b, r["key"], cooling(r, b), sizing_heat(r, b))
        sens += gains["outdoor_sensible_w"]
        wet += gains["outdoor_latent_w"]
        heat += gains["outdoor_heating_w"]
        evidence["outdoor_air"] = gains
    if "room_program" in b:
        if central_outdoor:
            gains = requirements(r, b, central=True)
            sens += gains["sensible_w"]
            wet += gains["latent_w"]
        else:
            gains = design_gains(r, b)
            sens += gains["sensible_w"] + gains["outdoor_sensible_w"]
            wet += gains["latent_w"] + gains["outdoor_latent_w"]
            heat += gains["outdoor_heating_w"]
        evidence["program"] = gains
    if min(sens, wet, heat) <= 0 or not math.isfinite(sens + wet + heat):
        raise ValueError("Invalid project conditions")
    return dict(sensible_w=sens, latent_w=wet, cooling_w=sens + wet, heating_w=heat, **evidence)
