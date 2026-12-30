"""Check the sparse search by a separate multiple-choice mixed-integer formulation."""

from collections import defaultdict
from math import isclose

import numpy as np


def _choices(join):
    """Derive support independently from the three pairwise clearance tables."""
    water, power = join.water.variants, join.power.variants
    wids = defaultdict(list)
    for w in water.values():
        wids[w.geometry].append(w)
    eids = defaultdict(list)
    for e in power.values():
        eids[e.geometry].append(e)
    groups = defaultdict(list)
    pairs, used, expected = [], set(), 0
    for a in join.air.variants.values():
        for ge in sorted(join.clear.ae[a.geometry]):
            support = join.clear.aw[a.geometry].intersection(join.clear.ew[ge])
            if not support:
                continue
            used.update(support)
            options = sum(len(wids[k]) for k in support)
            for e in eids[ge]:
                groups[support].append(len(pairs))
                pairs.append((a, e))
                expected += options
    if expected != join.counts["coordinated"]:
        raise ValueError("Independent compatibility count disagrees")
    return pairs, [w for w in water.values() if w.geometry in used], groups


class Bound:
    """Pick exactly one air-power pair and one compatible water system.

    The two peak rows give the maximum of hourly imports inside and outside
    booster duty. Opportunity cost uses one epigraph constraint per price case.
    """

    def __init__(self, join, decision, pairs, water, groups):
        self.pairs, self.water = pairs, water
        self.n = len(pairs) + len(water)
        self.rows, self.lower, self.upper = [], [], []
        self.join, self.decision = join, decision
        self._choose(groups)
        self._coefficients()

    def _add(self, vector, low=-np.inf, high=np.inf):
        self.rows.append(vector)
        self.lower.append(low)
        self.upper.append(high)

    def _zeros(self):
        return np.zeros(self.n + 2)

    def _choose(self, groups):
        a = self._zeros()
        a[:len(self.pairs)] = 1
        w = self._zeros()
        w[len(self.pairs):self.n] = 1
        self._add(a, 1, 1)
        self._add(w, 1, 1)
        for allowed, indices in groups.items():
            row = self._zeros()
            row[indices] = 1
            for i, system in enumerate(self.water, len(self.pairs)):
                if system.geometry in allowed:
                    row[i] = -1
            self._add(row, high=0)

    def _coefficients(self):
        join = self.join
        energy, capital, volume = self._zeros(), self._zeros(), self._zeros()
        on, off = self._zeros(), self._zeros()
        on[-2] = off[-2] = -1
        assets = {k: self._zeros() for k in join.book.scenarios}
        cache = {}
        for i, (a, e) in enumerate(self.pairs):
            key = a.job, e.uid
            if key not in cache:
                # Sum currents on every run and hour without the search's quadratic integrals.
                profile = join.profiles[a.job]
                watts = profile.facility_w.copy()
                for s in e.segments:
                    currents = sum(profile.currents[profile.index[r]] for r in s["rooms"])
                    watts += currents * currents * s["loop_ohm"]
                active = np.isin(profile.hour_endings, join.hours)
                cache[key] = (watts.sum() * profile.hours / 1000, watts[active].max(initial=0) / 1000,
                              watts[~active].max(initial=0) / 1000)
            energy[i], on[i], off[i] = cache[key]
            capital[i] = a.installed + e.installed
            for k in assets:
                assets[k][i] = a.present[k] + e.present[k]
        for i, w in enumerate(self.water, len(self.pairs)):
            on[i] = w.metrics["booster_w"] / 1000
            energy[i] = w.metrics["electricity_kwh"]
            volume[i] = w.metrics["water_m3"]
            capital[i] = w.installed
            for k in assets:
                assets[k][i] = w.present[k]
        self._add(on, high=0)
        self._add(off, high=0)
        if join.policy["capital_budget"] is not None:
            self._add(capital, high=join.policy["capital_budget"])
        regret = self._zeros()
        regret[-1] = 1
        self.objectives = dict(electricity=energy, capital=capital, minimax_regret=regret)
        for k, scenario in join.book.scenarios.items():
            spec = scenario.spec
            cost = assets[k] + volume * scenario.water_factor * spec["water_per_m3"]
            cost += energy * scenario.energy_factor * spec["electricity_per_kwh"]
            cost[-2] = scenario.energy_factor * spec["peak_per_kw_year"]
            self.objectives["lcc." + k] = cost
            if join.eligible:
                self._add(cost - regret, high=self.decision["best_cost"][k])
        self.objectives["weighted"] = (self.objectives["lcc." + join.book.reference]
                                       + join.policy["electricity_weight"] * energy)

    def solve(self):
        import scipy
        from scipy.optimize import Bounds, LinearConstraint, milp
        from scipy.sparse import csc_matrix

        matrix = LinearConstraint(csc_matrix(np.array(self.rows)), lb=self.lower, ub=self.upper)
        upper = np.full(self.n + 2, np.inf)
        upper[:self.n] = 1
        integer = np.zeros(self.n + 2, dtype=int)
        integer[:self.n] = 1
        bounds = Bounds(self._zeros(), upper)
        lookup = {o.ids: o for o in self.join.eligible}
        indexed = {o.uid: o for o in self.join.eligible}
        proof = dict(method="scipy.optimize.milp / HiGHS", scipy=scipy.__version__, binary=self.n,
                     continuous=2, constraints=len(self.rows), pair_choices=len(self.pairs),
                     water_choices=len(self.water), outcomes={})
        for label, vector in self.objectives.items():
            result = milp(vector, integrality=integer, bounds=bounds, constraints=matrix,
                          options=dict(mip_rel_gap=0.0))
            if result.status == 2 and not self.join.eligible:
                return dict(proof, status="infeasible")
            if not result.success or not self.join.eligible:
                raise ValueError("MILP did not confirm feasibility and optimum for " + label)
            idx, = np.flatnonzero(result.x[:len(self.pairs)] > 0.5)
            wid, = np.flatnonzero(result.x[len(self.pairs):self.n] > 0.5)
            a, e = self.pairs[idx]
            row = lookup.get((a.uid, self.water[wid].uid, e.uid))
            winner = indexed[self.decision["winners"][label]]
            expected = _value(winner, label)
            if row is None or any(not isclose(v, expected, abs_tol=1e-6, rel_tol=1e-10)
                                  for v in (result.fun, result.mip_dual_bound, _value(row, label))):
                raise ValueError(f"MILP bound or chosen design differs for {label}")
            proof["outcomes"][label] = dict(objective=expected, primal=float(result.fun),
                                             bound=float(result.mip_dual_bound), gap=float(result.mip_gap),
                                             solver_id=row.uid, ranked_id=winner.uid)
        return dict(proof, status="optimal")


def _value(row, label):
    if label.startswith("lcc."):
        return row.prices[label[4:]]
    return getattr(row, {"electricity": "kwh", "minimax_regret": "regret"}.get(label, label))


def certify(join, decision):
    pairs, water, groups = _choices(join)
    if not pairs:
        return dict(status="empty_geometric_support", pair_choices=0, water_choices=0)
    return Bound(join, decision, pairs, water, groups).solve()
