"""Water emitter rating and design point, adapted from EnergyPlus version 25.2.0.

Copyright (c) 1996-2025, The Board of Trustees of the University of Illinois,
The Regents of the University of California, through Lawrence Berkeley
National Laboratory (subject to receipt of any required approvals from the
U.S. Dept. of Energy), Oak Ridge National Laboratory, managed by UT-Battelle,
Alliance for Sustainable Energy, LLC, and other contributors. All rights reserved.
See emitter.json and ../plant/return_balance.LICENSE for attribution and changes.
"""

import math

import numpy as np

# Pure water heat capacity in J/(kg K) at 5 K intervals from 0 to 100 C.
CP = (
    4217,
    4198,
    4191,
    4185,
    4181,
    4179,
    4180,
    4180,
    4180,
    4180,
    4181,
    4183,
    4185,
    4188,
    4192,
    4196,
    4200,
    4203,
    4208,
    4213,
    4218,
)
RHO_INIT = 983.2  # kg/m3 at the engine's 60 C hot water conversion point
AIR_C = 18.0
AIR_CP = 1005.0


def water_cp(c):
    if (
        not np.all(np.isfinite(c))
        or np.any(np.asarray(c) < 0)
        or np.any(np.asarray(c) > 100)
    ):
        raise ValueError("Water properties outside emitter model")
    return np.interp(c, np.arange(0, 101, 5), CP)


def effectiveness(ua, air, water):
    small, large = sorted((air, water))
    ratio = small / large
    ntu = ua / small
    a = -ratio * ntu**0.78
    b = 0.0 if a < -20 else math.exp(a)
    c = (b - 1.0) * ntu**0.22 / ratio
    return 1.0 if c < -20 else 1.0 - math.exp(c)


def size(proposal, air_c, heating_w):
    """Translate the rating to an indicative full-flow, dry project condition."""
    w = proposal["rated_w"]
    supply = proposal["supply_c"]
    mass = proposal["design_kg_s"]
    limit = proposal["design_m3_s"] * RHO_INIT
    mean = supply - proposal["drop_k"] / 2
    if not all(
        math.isfinite(v) and v > 0
        for v in (w, air_c, heating_w, supply, mass, limit, mean)
    ):
        raise ValueError("Invalid emitter duty")
    air = (0.0062 + 0.0000275 * w) * AIR_CP
    rise = w / (2 * mass * float(water_cp(mean)))
    inlet, outlet = mean + rise, mean - rise
    leaving = AIR_C + w / air
    first, second = inlet - leaving, outlet - AIR_C
    result = dict(
        supply_c=supply,
        rating_air_c=AIR_C,
        rating_leave_c=leaving,
        rating_inlet_c=inlet,
        rating_outlet_c=outlet,
        air_c=air_c,
        heating_w=heating_w,
        max_kg_s=limit,
    )
    if not 1e-5 <= mass <= 10:
        return dict(result, reason="Unsupported rating flow")
    if min(first, second) <= 0:
        return dict(result, reason="Rating temperature cross")
    if supply <= air_c:
        return dict(result, reason="No heating temperature difference")
    lmtd = (
        first
        if first == second
        else (first - second) / math.log1p((first - second) / second)
    )
    ua = w / lmtd
    water = limit * float(water_cp(supply))
    eff = effectiveness(ua, air, water)
    available = eff * min(air, water) * (supply - air_c)
    return dict(
        result,
        reason=None,
        ua_w_k=ua,
        effectiveness=eff,
        full_flow_w=available,
        return_c=supply - available / water,
        residual_w=max(0, heating_w - available),
    )


def select(room, spec, option, air_c, heating_w):
    """Keep the first admissible setting in the project's authorized order."""
    from .radiant_model import proposal

    candidates = []
    for temp in (spec["supply_c"], *spec.get("fallback_supply_c", [])):
        selected = proposal(room, dict(spec, supply_c=temp), option)
        point = size(selected, air_c, heating_w)
        candidates.append(point)
        if point["reason"] is None:
            selected["rating"] = point
            return selected, candidates
    return None, candidates
