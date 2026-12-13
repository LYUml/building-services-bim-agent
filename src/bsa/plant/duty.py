"""Simultaneous design snapshots. Every performance assumption belongs to the brief."""

import math
import shapely as sh
from .recovery import effectiveness
from bsa.field.physics import (
    GetMoistAirEnthalpy as enthalpy,
    GetSatVapPres,
    GetHumRatioFromVapPres,
)


# The end strips already include this survey-coordinate allowance. Keep
# the design grid at the supplied origin and dimension the exact envelope.
END_ALLOWANCE_M = 0.01


def shell(m, b):
    p = sh.Polygon(m["outline"])
    x, y, X, Y = p.bounds
    n = m["storeys"]
    if (
        not p.is_valid
        or p.area <= 0
        or not isinstance(n, int)
        or not 2 <= n <= 6
        or abs(x + X) >= END_ALLOWANCE_M
        or abs(y + Y) >= END_ALLOWANCE_M
        or not 4.5 <= Y <= X + 0.002
        or X > 16
        or not 3 <= m["height_m"] / n <= 7
    ):
        raise ValueError(
            "Expected a centred longitudinal open floor plate and verified storeys"
        )
    if not all(math.isfinite(v) for v in (m["height_m"], x, y, X, Y)):
        raise ValueError("Invalid shell")
    if not (
        0 < b["fan_eff"] <= 1
        and b["margin"] >= 1
        and 0 < b["supply_w"] < b["room_w"] <= b["summer_w"]
        and b["winter_c"] < b["heat_c"] < b["cool_c"] < b["summer_c"]
        and b["supply_c"] < b["cool_c"]
        and b["heat_supply_c"] > b["heat_c"]
        and 0 <= b["glazing"] <= 1
        and b["ua_w_k"] >= 0
    ):
        raise ValueError("Inconsistent design conditions")
    if any(
        not math.isfinite(v) or v < 0
        for k, v in b.items()
        if isinstance(v, (int, float)) and not k.endswith("_c")
    ):
        raise ValueError("Invalid design inputs")
    if (
        min(
            b["rho"],
            b["cp"],
            b["latent_j_kg"],
            b["kinematic_viscosity"],
            *b["velocity_ms"].values(),
            b["max_pa_m"],
        )
        <= 0
        or len(b["unit_pa"]) != 2
    ):
        raise ValueError("Invalid air system parameters")
    if not all(0 < v <= 1000 for v in b["duct_mm"]):
        raise ValueError("Invalid duct family")
    return p, n, m["height_m"] / n, X * 2, Y * 2


def zones(m, b):
    p, n, h, L, W = shell(m, b)
    count = 2 if L <= 16 and p.area <= 230 else 4
    sensible, latent, vent = b["profiles"][m["use"]]
    if min(sensible, latent, vent) < 0:
        raise ValueError("Invalid occupancy")
    rows = []
    for i in range(n):
        for j in range(count):
            strip = sh.box(
                L * (j / count - 0.5) - (END_ALLOWANCE_M if not j else 0),
                -W,
                L * ((j + 1) / count - 0.5)
                + (END_ALLOWANCE_M if j == count - 1 else 0),
                W,
            )
            shape = p.intersection(strip)
            if shape.geom_type != "Polygon" or shape.area < 1:
                raise ValueError("Disjoint service zone")
            a = shape.area
            wall = p.boundary.intersection(strip).length * h
            glass = wall * b["glazing"]
            ua = (
                (wall - glass) * b["u_wall"]
                + glass * b["u_glass"]
                + a * ((i == 0) * b["u_floor"] + (i == n - 1) * b["u_roof"])
            )
            infil = a * h * b["ach"] * b["rho"] / 3600
            ua += infil * b["cp"]
            cooling = (
                ua * (b["summer_c"] - b["cool_c"])
                + sensible * a
                + glass * b["solar_w_m2_glass"]
            )
            heating = ua * (b["heat_c"] - b["winter_c"])
            wet = a * latent + infil * (b["summer_w"] - b["room_w"]) * b["latent_j_kg"]
            mass = max(
                cooling / b["cp"] / (b["cool_c"] - b["supply_c"]),
                heating / b["cp"] / (b["heat_supply_c"] - b["heat_c"]),
                wet / b["latent_j_kg"] / (b["room_w"] - b["supply_w"]),
            )
            q = (
                math.ceil(max(a * vent * 3.6, mass * 3600 * b["margin"] / b["rho"]) / 5)
                * 5
            )
            rows.append(
                dict(
                    id=f"{i + 1}{j + 1}",
                    area_m2=round(a, 5),
                    facade_m2=round(wall, 4),
                    ua_w_k=round(ua, 4),
                    cool_w=round(cooling, 3),
                    heat_w=round(heating, 3),
                    wet_w=round(wet, 3),
                    min_oa_m3h=round(a * vent * 3.6, 4),
                    q=q,
                )
            )
    for i in range(n):
        if (
            abs(
                sum(r["facade_m2"] for r in rows[i * count : (i + 1) * count])
                - p.length * h
            )
            > 0.002
        ):
            raise ValueError("Zone boundary coincident with facade, refine zoning")
    return rows


def plant(q, b, pressure, *, outdoor_m3h=None):
    mass = q * b["rho"] / 3600
    if not math.isfinite(mass) or mass <= 0:
        raise ValueError("Positive plant duty required")
    cap = mass * b["cp"]
    fraction = 1.0 if outdoor_m3h is None else outdoor_m3h / q
    if not 0 < fraction <= 1:
        raise ValueError("Outdoor air outside supply range")
    weather_cap = cap * fraction
    eps = effectiveness(b["ua_w_k"] / weather_cap, 1.0)
    summer = b["summer_c"] - eps * (b["summer_c"] - b["cool_c"])
    winter = b["winter_c"] + eps * (b["heat_c"] - b["winter_c"])
    from .wenta import power_w

    fan = [power_w(q / 3600, v, b["fan_eff"]) for v in pressure]
    recovered = [
        weather_cap * (b["summer_c"] - summer) / 1000,
        weather_cap * (winter - b["winter_c"]) / 1000,
    ]
    entering_w = b["summer_w"]
    bypass = b["winter_c"]
    if fraction < 1:
        from .mixing import state

        mixed = state(
            (fraction * mass, summer, entering_w),
            ((1 - fraction) * mass, b["cool_c"], b["room_w"]),
            b["pressure_pa"],
        )
        summer, entering_w = mixed["dry_c"], mixed["humidity_ratio"]
        # Winter figures are sensible only. Assume no heat gain from the return fan.
        winter = fraction * winter + (1 - fraction) * b["heat_c"]
        bypass = fraction * bypass + (1 - fraction) * b["heat_c"]
    # Ideal saturated coil followed by supply fan and trim heat.
    lo, hi = -40.0, b["supply_c"]

    def sat(t):
        return GetHumRatioFromVapPres(GetSatVapPres(t), b["pressure_pa"])

    if not sat(lo) <= b["supply_w"] <= sat(hi):
        raise ValueError("Invalid supply humidity ratio")
    for _ in range(48):
        mid = (lo + hi) / 2
        if sat(mid) < b["supply_w"]:
            lo = mid
        else:
            hi = mid
    trim = (
        mass * (enthalpy(b["supply_c"], b["supply_w"]) - enthalpy(hi, b["supply_w"]))
        - fan[0]
    )
    if trim < 0:
        raise ValueError("Supply fan heat exceeds available reheat")
    return dict(
        q=q,
        recovery=eps,
        summer_entering_c=summer,
        winter_entering_c=winter,
        winter_discharge_c=b["heat_c"] - eps * (b["heat_c"] - b["winter_c"]),
        cooling_coil_kw=mass
        * (enthalpy(summer, entering_w) - enthalpy(hi, b["supply_w"]))
        / 1000,
        heating_coil_kw=max(0, cap * (b["heat_supply_c"] - winter) - fan[0]) / 1000,
        frost_bypass_heat_kw=max(0, cap * (b["heat_supply_c"] - bypass) - fan[0])
        / 1000,
        condensate_kg_h=mass * (entering_w - b["supply_w"]) * 3600,
        coil_exit_c=hi,
        reheat_kw=trim / 1000,
        recovered_kw=recovered,
        **(
            dict(outdoor_m3h=outdoor_m3h, mixed_w=entering_w, winter_bypass_c=bypass)
            if outdoor_m3h is not None
            else {}
        ),
        static_pa=pressure,
        fan_electric_kw=[x / 1000 for x in fan],
    )
