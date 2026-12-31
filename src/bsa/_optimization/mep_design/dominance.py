"""Replace a service choice only with a cheaper, compatible choice of the same topology.

Air and power already have their joint cable losses and two hourly peak
envelopes. Water fixes booster duty and annual draw. The only remaining
coupling is the clearance set, the installed budget and nonnegative tariffs.
"""

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from math import isfinite

from .catalogue import total_utility


@dataclass(slots=True)
class _Choice:
    group: tuple
    capital: float
    assets: tuple
    kwh: float
    off_w: float
    on_w: float


def _pair(pair, support, cases):
    group = (support, pair.air.metrics["source_count"], pair.power.metrics["source_count"])
    return _Choice(group, pair.installed, tuple(pair.assets(k) for k in cases),
                   pair.electricity, pair.off_w, pair.on_w)


def _water(row, cases):
    m = row.metrics
    group = (m["source_count"], m["water_m3"], m["booster_w"], m["electricity_kwh"])
    return _Choice(group, row.installed, tuple(row.present[k] for k in cases),
                   m["electricity_kwh"], 0, m["booster_w"])


def _guards(pairs, waters, book, weight):
    """Keep close comparisons, including all potential reporting ties.

    Bound absolute totals before rounding, including the viewer's full weight
    range and a difference of two costs. Ten times the reporting tolerance
    covers rounding of the final additions as well as the tie band. These
    margins only retain extra rows. No objective or budget gets rounded.
    """
    def bound(fn):
        return sum(max((abs(fn(v)) for v in side), default=0) for side in (pairs, waters))

    for side in (pairs, waters):
        for v in side:
            if not all(isfinite(x) for x in (v.capital, *v.assets, v.kwh, v.on_w, v.off_w)):
                raise ValueError("Nonfinite coordination input")
    if any(not isfinite(w.group[1]) for w in waters):
        raise ValueError("Nonfinite water volume")
    kwh = bound(lambda v: v.kwh)
    peak = max(bound(lambda v: v.off_w), bound(lambda v: v.on_w)) / 1000
    volume = max((abs(w.group[1]) for w in waters), default=0)
    cost = max(bound(lambda v: v.assets[i]) + total_utility(case, kwh, peak, volume)
               for i, case in enumerate(book.scenarios.values()))
    scale = max(bound(lambda v: v.capital), 2 * cost, cost + max(25, weight) * kwh)
    if not isfinite(scale) or cost >= 1e100:
        raise ValueError("Coordination price envelope exceeds the supported range")
    return max(1e-6, 1e-11 * scale), max(1e-6, 1e-11 * kwh)


def _parents(rows, guards):
    """Each eliminated row points directly to a retained witness, never a chain."""
    cost_gap, kwh_gap = guards
    keep = defaultdict(list)
    parents = list(range(len(rows)))
    for i in sorted(parents, key=lambda k: rows[k].capital):
        v = rows[i]
        for j in keep[v.group]:
            w = rows[j]
            if v.capital - w.capital <= cost_gap:
                break
            if (w.on_w <= v.on_w and w.off_w <= v.off_w
                    and (w.kwh == v.kwh or v.kwh - w.kwh > kwh_gap)
                    and all(y - x > cost_gap for x, y in zip(w.assets, v.assets, strict=True))):
                parents[i] = j
                break
        if parents[i] == i:
            keep[v.group].append(i)
    return parents


def _same_energy(rows, parents):
    prices = defaultdict(list)
    for v, parent in zip(rows, parents, strict=True):
        if v.kwh == rows[parent].kwh:
            prices[parent].append(v.capital)
    return {k: sorted(prices[k]) for k in sorted(prices)}


def _count(costs, amount, limit):
    # Evaluate the actual sum, not a rearranged subtraction at a budget boundary.
    return len(costs) if limit is None else bisect_right(costs, limit, key=lambda v: amount + v)


class Reduction:
    """Retain the original joint ordinals, full budget census and tie multiplicity."""

    def __init__(self, pairs, support, alternatives, book, policy):
        self.pairs, self.support, self.alternatives = pairs, support, alternatives
        self.budget = policy["capital_budget"]
        rows = [_pair(p, s, book.scenarios) for p, s in zip(pairs, support, strict=True)]
        unique = {w.uid: w for items in alternatives for w in items}
        water = {uid: _water(w, book.scenarios) for uid, w in unique.items()}
        self.guards = _guards(rows, water.values(), book, policy["electricity_weight"])
        self.parents = _parents(rows, self.guards)
        self.equal = _same_energy(rows, self.parents)
        self.water_parents, self.water_equal = [], []
        prices = []
        for items in alternatives:
            options = [water[w.uid] for w in items]
            parents = _parents(options, self.guards)
            self.water_parents.append(parents)
            self.water_equal.append(_same_energy(options, parents))
            prices.append(sorted(v.capital for v in options))
        self.offsets = []
        self.coordinated = self.eligible = 0
        self.minimum = None
        for p, s in zip(pairs, support, strict=True):
            self.offsets.append(self.coordinated)
            self.coordinated += len(prices[s])
            self.eligible += _count(prices[s], p.installed, self.budget)
            cheapest = p.installed + prices[s][0]
            if self.minimum is None or cheapest < self.minimum:
                self.minimum = cheapest

    def rows(self):
        for i, amounts in self.equal.items():
            p, s = self.pairs[i], self.support[i]
            for j, costs in self.water_equal[s].items():
                w = self.alternatives[s][j]
                if self.budget is not None and p.installed + w.installed > self.budget:
                    continue
                ties = (len(amounts) * len(costs) if self.budget is None else
                        sum(_count(costs, price, self.budget) for price in amounts))
                yield self.offsets[i] + j + 1, p, w, ties

    def omitted(self, air, water, power):
        """An independent optimizer can legitimately pick a dearer energy tie."""
        for i, p in enumerate(self.pairs):
            if (p.air.uid, p.power.uid) != (air, power):
                continue
            s = self.support[i]
            for j, w in enumerate(self.alternatives[s]):
                if w.uid != water:
                    continue
                if self.budget is not None and p.installed + w.installed > self.budget:
                    return None
                if self.parents[i] != i or self.water_parents[s][j] != j:
                    return self.offsets[i] + j + 1, p, w
                return None
        return None

    def record(self):
        """Recover each ID as offset + water position + 1, even for skipped rows."""
        supports = [dict(water=[v.uid for v in items], witness=parents)
                    for items, parents in zip(self.alternatives, self.water_parents, strict=True)]
        pairs = [dict(air=p.air.uid, power=p.power.uid, support=self.support[i], offset=self.offsets[i],
                      witness=self.parents[i]) for i, p in enumerate(self.pairs)]
        return dict(schema="bsa.service-dominance/1", index_base=0, cost_guard=self.guards[0],
                    electricity_guard_kwh=self.guards[1], supports=supports, pairs=pairs)
