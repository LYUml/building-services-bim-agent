"""Radial routes in separate service planes. Pressure is a design-flow budget."""

import math
from itertools import pairwise
from functools import lru_cache

import shapely as sh
from bsa.network import friction_factor
from .spaces import KEEP_OUT
from .transfer import transfers as transfers


def envelope(elements, rooms, unit):
    footprint = sh.union_all([e["p"] for e in rooms])
    # Close partition gaps. External air space and neighbouring homes are excluded.
    obstacles = [
        e["p"]
        for e in elements
        if e["kind"] in KEEP_OUT or e["category"] == "area" and e["unit"] != unit
    ]
    return footprint.buffer(0.25).buffer(-0.25).difference(sh.union_all(obstacles))


@lru_cache(maxsize=8192)
def factor(re, roughness):
    if 2000 <= re < 4000:
        # Explicit trial upper envelope in the uncertain transition range.
        high, _ = friction_factor(4000, roughness)
        return max(64 / re, high), "transition allowance"
    return friction_factor(re, roughness)


def section(flow, mm, water, config):
    dia = mm / 1000
    v = flow / (1000 if water else 3600) / (math.pi * dia**2 / 4)
    dyn = config["rho"] * v**2 / 2
    viscosity = 1.31e-6 if water else config.get("kinematic_viscosity", 1.51e-5)
    if type(viscosity) not in (int, float) or not math.isfinite(viscosity) or viscosity <= 0:
        raise ValueError("Expected a positive kinematic viscosity in m2/s")
    re = v * dia / viscosity
    f, method = factor(re, config["roughness_mm"] / mm)
    return v, dyn, f * dyn / dia, method


def size(flow, water, config):
    for bore in sorted(config["inside_mm"]):
        v, dyn, gradient, method = section(flow, bore, water, config)
        if v <= config["max_velocity_ms"] and (
            not water or gradient <= config["max_pa_m"]
        ):
            return bore
    return max(config["inside_mm"])


def resistance(branch, b):
    water = branch["service"] in ("F", "R")
    cfg = b["water" if water else "air"]
    flow = branch["flow"]
    mm = branch["bore_mm"]
    v, dyn, gradient, method = section(flow, mm, water, cfg)
    pts = branch["points"]
    turns = len(pts) - 2
    length = sum(math.dist(a, c) for a, c in pairwise(pts))
    k = (cfg["fittings_k_per_leg"] if water else cfg["branch_k"]) + turns * b["air"][
        "turn_k"
    ]
    return dict(
        m=round(length, 4),
        turns=turns,
        velocity_ms=round(v, 4),
        pa_m=round(gradient, 4),
        pa=round(gradient * length + dyn * k, 3),
        method=method,
    )


def score(branches, b, errors):
    air, w = b["air"], b["water"]
    legs = {}
    critical = {"S": 0, "E": 0, "water": 0}
    cost = 0
    for r in branches:
        water = r["service"] in ("F", "R")
        cfg = w if water else air
        if (
            r["velocity_ms"] > cfg["max_velocity_ms"]
            or water
            and r["pa_m"] > w["max_pa_m"]
        ):
            errors.append(r["room"] + " outside size envelope")
        if water:
            legs[r["room"]] = legs.get(r["room"], 0) + r["pa"]
        else:
            k = r["service"]
            critical[k] = max(critical[k], r["pa"] + air["fixed_pa"])
        cost += (r["m"] + 0.5 * r["turns"]) * (r["bore_mm"] / 75) ** 0.6
    critical["water"] = (
        max(legs.values(), default=0) + w["coil_valves_pa"] if legs else 0
    )
    if max(critical["S"], critical["E"]) > air["external_pa"]:
        errors.append("air pressure budget")
    if critical["water"] > w["loop_pa"]:
        errors.append("water pressure budget")
    return dict(
        critical_pa=critical,
        turns=sum(r["turns"] for r in branches),
        length_m=round(sum(r["m"] for r in branches), 3),
        cost_index=round(cost, 4),
        failures=errors,
    )
