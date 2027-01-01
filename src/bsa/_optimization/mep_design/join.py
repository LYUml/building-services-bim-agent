"""Sparse join of all admitted annual designs and compatible utility networks."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import product
from math import fsum, isfinite, prod

from .catalogue import reduced, total_utility
from .dominance import Reduction
from .spatial import conflicts


def _by_layout(pool):
    grouped = defaultdict(list)
    for row in pool.variants.values():
        grouped[row.geometry].append(row)
    return grouped


class Clearance:
    """Geometric exclusions are independent of the chosen size within each outer reserve."""

    def __init__(self, air, water, power, gap):
        a, w, e = (pool.physical() for pool in (air, water, power))
        self.tables = {}
        self.aw = self._eligible("air_water", a, w, gap)
        self.ae = self._eligible("air_power", a, e, gap)
        self.ew = self._eligible("power_water", e, w, gap)
        self.output = dict(clearance_m=gap, pairs=self.tables,
                           potential_geometry_triples=len(a) * len(w) * len(e), compatible_geometries=0)

    def _eligible(self, key, left, right, gap):
        clash = conflicts(left, right, gap)
        rhs = list(right)
        rejected = int(clash.sum())
        self.tables[key] = dict(tested=int(clash.size), rejected=rejected,
                                compatible=int(clash.size) - rejected)
        # Many layouts have exactly the same exclusions. Share only immutable
        # sets within this gap and column order, bounding keys for diverse sites.
        shared = {}
        result = {}
        for layout, mask in zip(left, clash, strict=True):
            pattern = mask.tobytes()
            allowed = shared.get(pattern)
            if allowed is None:
                allowed = frozenset(rhs[i] for i in (~mask).nonzero()[0])
                if len(shared) < 64:
                    shared[pattern] = allowed
            result[layout] = allowed
        return result

    def intersect(self, a, e):
        return self.aw[a] & self.ew[e]


@dataclass(slots=True)
class Pair:
    air: object
    power: object
    loss: float
    off_w: float
    on_w: float

    @property
    def electricity(self):
        return self.air.metrics["electricity_kwh"] + self.loss

    @property
    def installed(self):
        return self.air.installed + self.power.installed

    def assets(self, name):
        return self.air.present[name] + self.power.present[name]


@dataclass(slots=True)
class Outcome:
    uid: str
    pair: Pair
    water: object
    capital: float
    kwh: float
    peak: float
    prices: dict
    lcc: float
    weighted: float
    regret: float = 0
    electricity_ties: int = 1

    @property
    def ids(self):
        return (self.pair.air.uid, self.water.uid, self.pair.power.uid)

    @property
    def feeds(self):
        return (self.pair.air.metrics["source_count"], self.water.metrics["source_count"],
                self.pair.power.metrics["source_count"])

    def record(self):
        a, w, e = self.ids
        return dict(id=self.uid, air=a, water=w, power=e, annual_job=self.pair.air.job,
                    electricity_kwh=self.kwh, peak_electric_kw=self.peak, initial_cost=self.capital,
                    cable_loss_kwh=self.pair.loss, booster_kwh=self.water.metrics["electricity_kwh"],
                    water_m3=self.water.metrics["water_m3"], life_cycle_cost=self.lcc,
                    weighted=self.weighted, max_regret=self.regret,
                    **{"lcc." + k: v for k, v in self.prices.items()})


def combine(index, pair, water, book, weight):
    m = water.metrics
    peak = max(pair.off_w, pair.on_w + m["booster_w"]) / 1000
    electricity = pair.electricity + m["electricity_kwh"]
    cost = {name: fsum((pair.assets(name), water.present[name],
                         total_utility(case, electricity, peak, m["water_m3"])))
            for name, case in book.scenarios.items()}
    lcc = cost[book.reference]
    value = lcc + weight * electricity
    if not all(isfinite(v) for v in (*cost.values(), value, electricity, peak)):
        raise ValueError("Nonfinite building evaluation")
    return Outcome(f"J{index:07d}", pair, water, pair.installed + water.installed,
                   electricity, peak, cost, lcc, value)


class Join:
    """Cross the full physical catalogues without materialising incompatible triples."""

    def __init__(self, pools, profiles, book, brief):
        self.air, self.water, self.power = pools
        self.book = book
        self.policy = brief["policy"]
        self.profiles = profiles
        self.hours = self.water.config["hardware"]["hour_endings"]
        self.clear = Clearance(*pools, brief["clearance_m"])
        self.pairs = []
        self.eligible = []
        self.minimum_capital = None
        self.counts = dict(pooled=prod(len(p.variants) for p in pools), coordinated=0,
                           rejected_by_budget=0, eligible=0)
        self.reduction = None
        self._search(reduced(brief))

    def _measure(self, job, electrical):
        profile = self.profiles[job]
        segments = electrical.segments
        return profile.loss_kwh(segments), *profile.peaks(segments, self.hours)

    def _search(self, reduce):
        a, w, e = map(_by_layout, (self.air, self.water, self.power))
        readings = {}
        supports, alternatives, indices = {}, [], []
        for ga, air in a.items():
            for ge in sorted(self.clear.ae[ga]):
                layouts = self.clear.intersect(ga, ge)
                if not layouts:
                    continue
                self.clear.output["compatible_geometries"] += len(layouts)
                if layouts not in supports:
                    supports[layouts] = len(alternatives)
                    alternatives.append([item for g in sorted(layouts) for item in w[g]])
                support = supports[layouts]
                for mechanical, electrical in product(air, e[ge]):
                    key = mechanical.job, electrical.uid
                    if key not in readings:
                        readings[key] = self._measure(mechanical.job, electrical)
                    pair = Pair(mechanical, electrical, *readings[key])
                    self.pairs.append(pair)
                    indices.append(support)
        if reduce:
            self._reduced(indices, alternatives)
        else:
            self._full(indices, alternatives)
        self.counts.update(loss_calculations=len(readings),
                           air_power_pairs=len(self.pairs), minimum_coordinated_capital=self.minimum_capital,
                           rejected_by_space=self.counts["pooled"] - self.counts["coordinated"])

    def _full(self, indices, alternatives):
        budget = self.policy["capital_budget"]
        for pair, support in zip(self.pairs, indices, strict=True):
            for water in alternatives[support]:
                self.counts["coordinated"] += 1
                capital = pair.installed + water.installed
                if self.minimum_capital is None or capital < self.minimum_capital:
                    self.minimum_capital = capital
                if budget is not None and capital > budget:
                    self.counts["rejected_by_budget"] += 1
                    continue
                self.eligible.append(combine(self.counts["coordinated"], pair, water, self.book,
                                             self.policy["electricity_weight"]))
        self.counts["eligible"] = len(self.eligible)

    def _reduced(self, indices, alternatives):
        study = self.reduction = Reduction(self.pairs, indices, alternatives, self.book, self.policy)
        self.minimum_capital = study.minimum
        for index, pair, water, ties in study.rows():
            row = combine(index, pair, water, self.book, self.policy["electricity_weight"])
            row.electricity_ties = ties
            self.eligible.append(row)
        self.counts.update(coordinated=study.coordinated, eligible=study.eligible,
                           rejected_by_budget=study.coordinated - study.eligible,
                           retained=len(self.eligible), strictly_dominated=study.eligible - len(self.eligible))

    def omitted(self, ids, best_cost):
        """Reconstruct a feasible non-retained MILP witness from the full catalogue."""
        if self.reduction is not None and (entry := self.reduction.omitted(*ids)):
            row = combine(*entry, self.book, self.policy["electricity_weight"])
            row.regret = max(row.prices[k] - low for k, low in best_cost.items())
            return row
        return None
