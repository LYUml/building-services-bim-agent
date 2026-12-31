"""Sparse join of all admitted annual designs and compatible utility networks."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import product
from math import fsum, isfinite, prod

from .catalogue import total_utility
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
        self.tables[key] = dict(tested=int(clash.size), rejected=int(clash.sum()),
                                compatible=int(clash.size - clash.sum()))
        return {k: frozenset(rhs[i] for i in (~mask).nonzero()[0])
                for k, mask in zip(left, clash, strict=True)}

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
        self._search()

    def _search(self):
        a, w, e = map(_by_layout, (self.air, self.water, self.power))
        readings = {}
        budget = self.policy["capital_budget"]
        for ga, air in a.items():
            for ge in sorted(self.clear.ae[ga]):
                layouts = sorted(self.clear.intersect(ga, ge))
                if not layouts:
                    continue
                self.clear.output["compatible_geometries"] += len(layouts)
                waters = [item for g in layouts for item in w[g]]
                for mechanical, electrical in product(air, e[ge]):
                    key = mechanical.job, electrical.uid
                    if key not in readings:
                        profile = self.profiles[mechanical.job]
                        segments = electrical.segments
                        readings[key] = (profile.loss_kwh(segments), *profile.peaks(segments, self.hours))
                    pair = Pair(mechanical, electrical, *readings[key])
                    self.pairs.append(pair)
                    for water in waters:
                        self.counts["coordinated"] += 1
                        capital = pair.installed + water.installed
                        if self.minimum_capital is None or capital < self.minimum_capital:
                            self.minimum_capital = capital
                        if budget is not None and capital > budget:
                            self.counts["rejected_by_budget"] += 1
                            continue
                        row = combine(self.counts["coordinated"], pair, water, self.book,
                                      self.policy["electricity_weight"])
                        self.eligible.append(row)
        self.counts.update(eligible=len(self.eligible), loss_calculations=len(readings),
                           air_power_pairs=len(self.pairs), minimum_coordinated_capital=self.minimum_capital,
                           rejected_by_space=self.counts["pooled"] - self.counts["coordinated"])
