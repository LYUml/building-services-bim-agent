"""Background leakage and explicit mechanical intake loads in SI units."""


def background(brief, key):
    spec = brief.get("_intake")
    if spec and key in spec["zones"]:
        return spec["background_ach"]
    return brief["loads"]["ach"]


def additions(loads, flow_l_s, fan_w, cool_c, heat_c):
    """Project design density. No credit for fan heat on the winter design duty."""
    mass = flow_l_s * 0.001 * loads["rho"]
    return dict(
        outdoor_sensible_w=mass * loads["cp"] * (loads["hot_c"] - cool_c) + fan_w,
        outdoor_latent_w=mass * loads["latent_heat"] * loads["delta_w"],
        outdoor_heating_w=mass * loads["cp"] * (heat_c - loads["cold_c"]),
    )


def design(brief, key, cool_c, heat_c):
    spec = brief["_intake"]
    row = spec["zones"][key]
    power_w = row["flow_l_s"] * 0.001 * row["pressure_pa"] / row["total_efficiency"]
    return dict(
        **row,
        background_ach=spec["background_ach"],
        design_fan_w=power_w,
        **additions(brief["loads"], row["flow_l_s"], power_w, cool_c, heat_c),
    )
