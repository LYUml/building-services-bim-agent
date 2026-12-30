"""Financial comparisons on a common set of technically admissible alternatives."""

from math import fsum

from bsa.optimization.policy import identifier, number, table


def regret(alternatives):
    """Absolute present-cost opportunity loss under each complete price case."""
    table(alternatives, "admissible alternatives")
    names = sorted(table(next(iter(alternatives.values())), "price cases"))
    for uid, costs in alternatives.items():
        if not isinstance(costs, dict) or set(costs) != set(names):
            raise ValueError(f"Different economic coverage for {uid}")
        for name, value in costs.items():
            number(value, name)
    minima = {name: min(costs[name] for costs in alternatives.values()) for name in names}
    losses = {uid: {n: costs[n] - minima[n] for n in names} for uid, costs in alternatives.items()}
    worst = {uid: max(losses[uid].values()) for uid in losses}
    best = min(worst.values())
    return dict(
        minimum_cost=minima,
        minimizing_ids={n: sorted(uid for uid in losses if losses[uid][n] == 0) for n in names},
        minimax_regret=best, minimax_ids=sorted(uid for uid in worst if worst[uid] == best),
        worst_by_id=worst,
    )


def tariff_intervals(lines):
    """Lower envelope for a nonnegative flat year-one tariff.

    Each line is (present cost excluding electricity, discounted lifetime kWh).
    The minimum has non-increasing slope. Intervals omit isolated point ties
    and retain all identical co-optima. Feasibility is held fixed.
    """
    table(lines, "tariff alternatives")
    by_slope = {}
    for uid, (fixed, slope) in lines.items():
        identifier(uid, "design")
        number(fixed, "cost before electricity")
        number(slope, "discounted kWh", minimum=0)
        if slope not in by_slope or fixed < by_slope[slope][0]:
            by_slope[slope] = (fixed, [uid])
        elif fixed == by_slope[slope][0]:
            by_slope[slope][1].append(uid)
    hull = []
    for slope in sorted(by_slope, reverse=True):
        fixed, ids = by_slope[slope]
        while hull:
            last = hull[-1]
            cross = (fixed - last["fixed"]) / (last["discounted_kwh"] - slope)
            if cross > last["from_per_kwh"]:
                number(cross, "tariff changeover")
                last["until_per_kwh"] = cross
                break
            hull.pop()
        hull.append(dict(from_per_kwh=cross if hull else 0.0, until_per_kwh=None,
                         ids=sorted(ids), fixed=fixed, discounted_kwh=slope))
    return hull


def tariff_line(costs, electricity_kwh):
    """Changing the energy price leaves the peak charge and other costs unchanged."""
    fixed = fsum(v for name, v in costs["present"].items() if name != "electricity")
    return fixed, electricity_kwh * costs["kwh_present_factor"]
