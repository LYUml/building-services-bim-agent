"""Check the sparse search by a separate multiple-choice mixed-integer formulation."""

from array import array
from collections import defaultdict
from functools import lru_cache
from math import isclose

import numpy as np

from . import census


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


def _compatibility(pair_count, water, groups):
    """Two choice equalities and one inequality per distinct set of compatible water layouts."""
    from scipy.sparse import csr_matrix

    by_layout = defaultdict(list)
    for column, system in enumerate(water, pair_count):
        by_layout[system.geometry].append(column)
    n = pair_count + len(water)
    # The first two rows each sum one family of binary choices to one.
    columns = array("i", range(n))
    offsets = [0, pair_count, n]
    for allowed, indices in groups.items():
        # A selected pair needs a selected water alternative on an allowed layout.
        columns.extend(indices)
        for geometry in allowed:
            columns.extend(by_layout[geometry])
        offsets.append(len(columns))
    indices = np.asarray(columns)
    values = np.ones(len(columns))
    values[n:] = np.where(indices[n:] < pair_count, 1., -1.)
    return csr_matrix((values, indices, offsets), shape=(len(groups) + 2, n + 2)).tocsc()


def _hourly_load(profile, hours):
    """Replay ordered downstream currents independently of the search integrals."""
    active = np.isin(profile.hour_endings, hours)
    inactive = ~active

    @lru_cache(maxsize=32)
    def squared(rooms):
        current = sum(profile.currents[profile.index[r]] for r in rooms)
        return current * current

    def load(segments):
        watts = profile.facility_w.copy()
        for segment in segments:
            watts += squared(tuple(segment["rooms"])) * segment["loop_ohm"]
        return (watts.sum() * profile.hours / 1000, watts[active].max(initial=0) / 1000,
                watts[inactive].max(initial=0) / 1000)

    return load


class Bound:
    """Pick exactly one air-power pair and one compatible water system.

    The two peak rows give the maximum of hourly imports inside and outside
    booster duty. Opportunity cost uses one epigraph constraint per price case.
    """

    def __init__(self, join, decision, pairs, water, groups):
        self.pairs, self.water = pairs, water
        self.groups = groups
        self.n = len(pairs) + len(water)
        self.compatibility = _compatibility(len(pairs), water, groups)
        self.lower = [1, 1] + [-np.inf] * len(groups)
        self.upper = [1, 1] + [0] * len(groups)
        self.rows = []
        self.join, self.decision = join, decision
        self._coefficients()

    def _add(self, vector, low=-np.inf, high=np.inf):
        self.rows.append(vector)
        self.lower.append(low)
        self.upper.append(high)

    def _zeros(self):
        return np.zeros(self.n + 2)

    def _coefficients(self):
        join = self.join
        energy, capital, volume = self._zeros(), self._zeros(), self._zeros()
        on, off = self._zeros(), self._zeros()
        on[-2] = off[-2] = -1
        assets = {k: self._zeros() for k in join.book.scenarios}
        cache = {}
        job = load = None
        for i, (a, e) in enumerate(self.pairs):
            key = a.job, e.uid
            if key not in cache:
                if load is None or job != a.job:
                    job = a.job
                    load = _hourly_load(join.profiles[job], join.hours)
                cache[key] = load(e.segments)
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

    def _over_budget(self, i, j):
        """Separate an over-budget integer witness without moving the budget.

        HiGHS can accept small residuals on a currency row. If this witness
        exceeds the declared limit, every pair unaffordable with this water
        system is also unaffordable with any costlier water system.
        """
        budget = self.join.policy["capital_budget"]
        capital = self.objectives["capital"]
        count = len(self.pairs)
        water = capital[count:self.n]
        pairs = capital[:count]
        if budget is None or pairs[i] + water[j] <= budget:
            return None
        excluded = pairs + water[j] > budget
        other = water >= water[j]
        row = self._zeros()
        row[:count] = excluded
        row[count:self.n] = other
        return row, dict(minimum_pair_cost=float(pairs[excluded].min()), minimum_water_cost=float(water[j]),
                         pairs=int(excluded.sum()), water=int(other.sum()))

    def solve(self):
        import scipy
        from scipy.optimize import Bounds, LinearConstraint, milp
        from scipy.sparse import csc_matrix, vstack

        matrix = vstack((self.compatibility, csc_matrix(np.asarray(self.rows))), format="csc")
        matrix = LinearConstraint(matrix, lb=self.lower, ub=self.upper)
        upper = np.full(self.n + 2, np.inf)
        upper[:self.n] = 1
        integer = np.zeros(self.n + 2, dtype=int)
        integer[:self.n] = 1
        bounds = Bounds(self._zeros(), upper)
        lookup = {o.ids: o for o in self.join.eligible}
        indexed = {o.uid: o for o in self.join.eligible}
        proof = dict(method="scipy.optimize.milp / HiGHS", scipy=scipy.__version__, binary=self.n,
                     continuous=2, constraints=len(self.lower), pair_choices=len(self.pairs),
                     water_choices=len(self.water), outcomes={})
        options = dict(mip_rel_gap=0.0)
        if self.join.reduction is not None:
            proof["full_product"] = census.check(self, _value)
            # On wide multiple-choice rows HiGHS presolve can cost more
            # than solving the original model. Keep every binary column.
            if self.n >= 2048:
                proof["presolve"] = options["presolve"] = False
        cuts = {}
        for label, vector in self.objectives.items():
            while True:
                result = milp(vector, integrality=integer, bounds=bounds,
                              constraints=[matrix, *cuts.values()] if cuts else matrix,
                              options=options.copy())
                if result.status == 2 and not self.join.eligible:
                    return dict(proof, status="infeasible")
                if not result.success:
                    raise ValueError("MILP did not confirm feasibility and optimum for " + label)
                idx, = np.flatnonzero(result.x[:len(self.pairs)] > 0.5)
                wid, = np.flatnonzero(result.x[len(self.pairs):self.n] > 0.5)
                cut = self._over_budget(idx, wid)
                if cut is None:
                    break
                coefficients, record = cut
                threshold = record["minimum_water_cost"]
                if threshold in cuts:
                    raise ValueError("MILP repeated a forbidden capital combination")
                cuts[threshold] = LinearConstraint(csc_matrix(coefficients.reshape(1, -1)), ub=1)
                proof.setdefault("capital_cuts", []).append(record)
                proof["constraints"] += 1
            if not self.join.eligible:
                raise ValueError("MILP found an unrecorded feasible combination")
            a, e = self.pairs[idx]
            ids = a.uid, self.water[wid].uid, e.uid
            row = lookup.get(ids)
            if row is None:
                row = self.join.omitted(ids, self.decision["best_cost"])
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
