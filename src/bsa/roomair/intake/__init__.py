"""Optional, constant mechanical intake in addition to declared background leakage."""

from math import isfinite

from bsa.readback.model import identifier, number


def _record(data, keys):
    if not isinstance(data, dict) or set(data) != set(keys.split()):
        raise ValueError("Expected outdoor-air fields: " + keys)


def validate(spec, rooms=None):
    _record(spec, "source background_ach zones")
    identifier(spec["source"], "outdoor-air design source")
    if number(spec["background_ach"]) < 0:
        raise ValueError("Specify nonnegative background infiltration in ACH")
    feeds = spec["zones"]
    if not isinstance(feeds, dict) or not feeds:
        raise ValueError("Identify rooms receiving mechanical intake")
    for key, row in feeds.items():
        identifier(key, "outdoor-air zone")
        _record(row, "flow_l_s pressure_pa total_efficiency")
        q, p, eta = (number(row[k], positive=True) for k in ("flow_l_s", "pressure_pa", "total_efficiency"))
        if eta > 1 or not isfinite(q * p / eta):
            raise ValueError("Expected finite fan duty and total efficiency in (0,1]")
    if rooms is not None and not feeds.keys() <= {r["key"] for r in rooms}:
        raise ValueError("Unknown mechanical outdoor-air zone")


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
