"""Allocate a changed room duty to adjustable return air terminals.

Adapted from EquipConfiguration::calcReturnFlows in EnergyPlus version 25.2.0.
Copyright (c) 1996-2025, The Board of Trustees of the University of Illinois,
The Regents of the University of California through Lawrence Berkeley National
Laboratory, Oak Ridge National Laboratory, Alliance for Sustainable Energy,
LLC, and other contributors. See return_balance.LICENSE for the full notice
and return_balance.json for the revision, hashes and modifications.
"""

from fractions import Fraction
import math

from . import wenta


def volume(value):
    """Use exact decimal schedule values while distributing the balance."""
    return Fraction(str(wenta.number(value, "return balance volume", positive=True)))


def _schedule(result, target, bounds):
    # Keep the sum of the printed tenths exact when the total and all limits
    # are representable on that grid. Never round a branch through a limit.
    if len(result) == 1 or (target * 10).denominator != 1:
        return result
    tenths = {m: math.floor(v * 10) for m, v in result.items()}
    extra = int(target * 10) - sum(tenths.values())
    order = sorted(result, key=lambda m: (tenths[m] - 10 * result[m], m))
    for mark in order[:extra]:
        tenths[mark] += 1
    scaled = {m: Fraction(v, 10) for m, v in tenths.items()}
    if any(q <= 0 or not bounds[m][0] <= q <= bounds[m][1] for m, q in scaled.items()):
        return result
    return scaled


def allocate(nodes, adjustable, delta, group):
    """Scale prior adjustable duties and retain the fixed return subtotal."""
    before = {m: volume(nodes[m]["duty_m3h"]) for m in sorted(adjustable)}
    target = sum(before.values()) + delta
    if not before or target <= 0:
        raise ValueError("Need positive adjustable return duty for " + group)
    bounds = {}
    for mark, start in before.items():
        curve = nodes[mark].get("loss_curve")
        if curve:
            points = curve["points"]
            lo, hi = Fraction(str(points[0][0])), Fraction(str(points[-1][0]))
        else:
            lo, hi = 0, math.inf
        if not lo <= start <= hi:
            raise ValueError("Prior duty outside return curve at " + mark)
        bounds[mark] = lo, hi

    # Port of the proportional adjustment factor. Apply it only to unfixed
    # nodes, then reallocate the remainder after each new binding constraint.
    result = {}
    free = before.copy()
    while free:
        remaining = target - sum(result.values())
        if remaining <= 0:
            break
        factor = remaining / sum(free.values())
        trial = {m: q * factor for m, q in free.items()}
        limited = {
            m: max(bounds[m][0], min(q, bounds[m][1]))
            for m, q in trial.items()
            if not bounds[m][0] <= q <= bounds[m][1]
        }
        if not limited:
            result.update(trial)
            break
        for mark, value in limited.items():
            result[mark] = value
            del free[mark]
    if result.keys() != before.keys() or sum(result.values()) != target:
        raise ValueError(
            f"Return curve limits cannot serve {group} at {float(target):g} m3/h. Check {', '.join(before)}"
        )
    scheduled = (
        _schedule(result, target, bounds)
        if all((v * 10).denominator == 1 for v in before.values())
        else result
    )
    return {
        m: dict(
            before_m3h=float(start),
            after_m3h=float(scheduled[m]),
            basis="proportional",
            curve_basis=nodes[m].get("loss_curve", {}).get("basis", "unverified"),
            bound="minimum"
            if scheduled[m] == bounds[m][0]
            else "maximum"
            if scheduled[m] == bounds[m][1]
            else None,
            rounding_m3h=float(scheduled[m] - result[m]),
        )
        for m, start in before.items()
        if scheduled[m] != start
    }
