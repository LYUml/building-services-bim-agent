"""Manufacturer H-tap / network operating points and the condensate and charge budgets."""

from decimal import Decimal, ROUND_HALF_UP
import json
import math
from pathlib import Path
import numpy as np
from scipy.optimize import brentq
from . import terminals

DATA = json.loads(Path(__file__).with_name("catalogue.json").read_bytes())
LOW = json.loads(Path(__file__).with_name("low_fan.json").read_bytes())
CFM = 0.4719474432


def lookup(rows, x, col):
    if not rows[0][0] <= x <= rows[-1][0]:
        raise ValueError("Outside manufacturer curve")
    return float(np.interp(x, [v[0] for v in rows], [v[col] for v in rows]))


def air(device, span, b, *, model="TMRA", include_low=False):
    """Find a balancing resistance once. Hold it constant under filter loading."""
    cfg = b["split"]
    prod = DATA["devices"][device[0]]
    curve = DATA["fan_samples"][prod["fan"]]
    terminal = terminals.rows(model, device[8])
    q = device[5]
    d = device[8] / 1000
    limits = b["limits"]
    length = span - 1.42
    if length < 0.29 or q <= 0 or prod["outdoor"] != device[1]:
        raise ValueError("Product pairing or duct length")

    def available(x):
        return lookup(curve, x, 1)

    def jet(x, c):
        return lookup(terminal, x / CFM, c)

    def required(x):
        v = x * 0.001 / (math.pi * d * d / 4)
        return (
            (limits["friction_factor"] * length / d + limits["k"])
            * b["loads"]["rho"]
            * 0.5
            * v
            * v
            + limits["return_pa"] * (x / q) ** 2
            + jet(x, 4) * 249.08891
        )

    dp = available(q) - required(q)
    if not 0 <= dp <= cfg["trim_limit_pa"]:
        raise ValueError("No feasible balancing allowance")

    def operating(trim, extra, tap=curve):
        def f(x):
            return lookup(tap, x, 1) - required(x) - (trim + extra) * (x / q) ** 2

        start = max(tap[0][0], terminal[0][0] * CFM)
        end = min(tap[-1][0], terminal[-1][0] * CFM)
        if start >= end or f(start) < 0 or f(end) > 0:
            return None
        return brentq(f, start, end)

    unbalanced = operating(0, 0)
    set_flow = operating(dp, 0)
    dirty = operating(dp, cfg["filter_allowance_pa"])
    if set_flow is None or dirty is None:
        raise ValueError("Filter condition exceeds verified fan range")
    nc = next(r[5] for r in terminal if r[0] >= q / CFM)
    reduced = {}
    if include_low or cfg.get("low_fan_network"):
        low = LOW["samples"][prod["fan"]]
        duty = dict(
            tap="L", source=DATA["sources"][prod["fan"]]["sha256"], field_verified=False
        )
        for name, extra in (("clean", 0), ("loaded", cfg["filter_allowance_pa"])):
            flow = operating(dp, extra, low)
            duty[name] = (
                None
                if flow is None
                else dict(
                    lps=flow,
                    fan_pa=lookup(low, flow, 1),
                    loss_pa=required(flow) + (dp + extra) * (flow / q) ** 2,
                    t50_m=jet(flow, 3) * 0.3048,
                )
            )
        duty["status"] = "modelled" if duty["clean"] and duty["loaded"] else "review"
        reduced["low_fan"] = duty
    return dict(
        **reduced,
        **(
            dict(terminal=model, assembly=terminals.assembly(device[8], name=model))
            if model in terminals.PANELS
            else {}
        ),
        fan=prod["fan"],
        tap="H",
        target_lps=q,
        fan_pa=available(q),
        path_pa=required(q),
        trim_pa=dp,
        unbalanced_lps=unbalanced,
        balanced_lps=set_flow,
        dirty_lps=dirty,
        dirty_t50_m=jet(dirty, 3) * 0.3048,
        t150_m=jet(q, 1) * 0.3048,
        t100_m=jet(q, 2) * 0.3048,
        t50_m=jet(q, 3) * 0.3048,
        terminal_nc_upper=nc,
        indoor_catalogue_dba=prod["indoor_high_dba"],
        status="pass"
        if dirty / q >= cfg["min_delivery"]
        and nc <= cfg["nc_max"]
        and prod["indoor_high_dba"] <= cfg["indoor_rating_limit"]
        else "fail",
        field_verified=False,
    )


def refrigerant(prod, liquid, gas, rise):
    if not (
        prod["min_m"] <= liquid <= prod["max_m"]
        and prod["min_m"] <= gas <= prod["max_m"]
        and abs(rise) <= prod["lift_m"]
    ):
        raise ValueError("Refrigerant length or lift outside installation limits")
    raw = max(0.0, liquid - prod["charge_from_m"]) * prod["extra_g_m"] / 1000
    extra = float(Decimal(str(raw)).quantize(Decimal(".01"), rounding=ROUND_HALF_UP))
    return dict(
        liquid_m=liquid,
        gas_m=gas,
        lift_m=rise,
        extra_kg=extra,
        charge_kg=prod["factory_kg"] + extra,
        length_margin_m=prod["max_m"] - liquid,
        field_verified=False,
    )


def drainage(plan_m, drop, latent, b):
    """Uniform half-full circular gravity run. The pump discharge is a separate check."""
    s = b["split"]
    if not (plan_m > 0 and drop > 0 and drop / plan_m >= 0.01 - 1e-8 and latent > 0):
        raise ValueError("Condensate gradient or duty")
    bore = s["drain_bore_mm"] * 0.001
    if not 0.02 <= bore < 0.026 or not 0.007 <= s["manning_n"] <= 0.03:
        raise ValueError("Check internal bore and roughness")
    slope = drop / plan_m
    capacity = (
        math.pi
        * bore**2
        / 8
        * (bore / 4) ** (2 / 3)
        * math.sqrt(slope)
        / s["manning_n"]
        * 3600000
    )
    condensate = latent / b["loads"]["latent_heat"] * 3600
    flow = max(s["pump_design_lph"], condensate * s["drain_factor"])
    return dict(
        slope=slope,
        fall_mm=drop * 1000,
        plan_m=plan_m,
        peak_lph=condensate,
        check_lph=flow,
        capacity_lph=capacity,
        spans=math.ceil(plan_m / 1.2),
        status="pass" if capacity >= flow else "fail",
        pump_verified=False,
        downstream_verified=False,
    )
