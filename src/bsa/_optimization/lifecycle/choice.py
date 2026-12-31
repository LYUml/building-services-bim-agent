"""Financial comparisons on a common set of technically admissible alternatives."""

from math import fsum, inf

from bsa.design_inputs import identifier, number, table


class PriceMinima:
    """Keep all witnesses to each minimum over the same admissible alternatives."""

    def __init__(self, names, alternatives):
        self.costs = dict.fromkeys(names, inf)
        self.witnesses = {k: [] for k in self.costs}
        for candidate, costs in alternatives:
            if not isinstance(costs, dict) or costs.keys() != self.costs.keys():
                raise ValueError("Different economic coverage across alternatives")
            for name, value in costs.items():
                number(value, name)
                if value < self.costs[name]:
                    self.costs[name] = value
                    self.witnesses[name] = [candidate]
                elif value == self.costs[name]:
                    self.witnesses[name].append(candidate)
        if not self.costs or inf in self.costs.values():
            raise ValueError("Expected alternatives with complete price cases")

    def worst(self, costs):
        """Evaluate one of the observed alternatives without a matrix of losses."""
        return max(costs[k] - low for k, low in self.costs.items())


def regret(alternatives):
    """Absolute present-cost opportunity loss under each complete price case."""
    table(alternatives, "admissible alternatives")
    names = sorted(table(next(iter(alternatives.values())), "price cases"))
    minima = PriceMinima(names, alternatives.items())
    worst = {uid: minima.worst(costs) for uid, costs in alternatives.items()}
    best = min(worst.values())
    return dict(
        minimum_cost=minima.costs,
        minimizing_ids={k: sorted(ids) for k, ids in minima.witnesses.items()},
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
