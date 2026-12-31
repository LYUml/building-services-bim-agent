"""Stable decisions, Pareto ties and scenario opportunity costs."""

from collections import defaultdict
from math import isclose
from operator import attrgetter

from bsa.lifecycle.choice import PriceMinima
from bsa.optimization.tradeoffs import Pareto

_tie = attrgetter("lcc", "kwh", "capital", "ids", "uid")
_criteria = {
    "weighted": attrgetter("weighted"), "capital": attrgetter("capital"),
    "electricity": attrgetter("kwh"), "minimax_regret": attrgetter("regret"),
}


def tie_counts(indexed, winners):
    """Count near-equal values for reporting only, after the exact decisions."""
    def count(value, winner, *, energy=False):
        best = value(indexed[winner])
        return sum(getattr(row, "electricity_ties", 1) if energy else 1 for row in indexed.values()
                   if isclose(value(row), best, abs_tol=1e-7, rel_tol=1e-12))

    result = {}
    for key, winner in winners.items():
        if key.startswith("lcc."):
            result[key] = count(lambda row, case=key[4:]: row.prices[case], winner)
        else:
            result[key] = count(_criteria[key], winner, energy=key == "electricity")
    return result


def _best(rows, value):
    """Compare service IDs only when two designs tie on the primary criterion."""
    candidates = iter(rows)
    best = next(candidates)
    low = value(best)
    for row in candidates:
        current = value(row)
        if current < low or (current == low and _tie(row) < _tie(best)):
            best, low = row, current
    return best.uid


def front(rows):
    """Keep all ties on the two-dimensional cost and annual energy frontier."""
    points = Pareto()
    for row in rows:
        # Many layouts have identical annual use but different installed costs.
        points.add((row.kwh, row.lcc), row)
    yield from sorted(points.rows(), key=attrgetter("lcc", "kwh", "ids"))


def rank(join):
    rows = join.eligible
    if not rows:
        return dict(selected=None, winners={}, best_cost={}, best_by_feeds={}, pareto_ids=[])

    minima = PriceMinima(join.book.scenarios, ((r, r.prices) for r in rows))
    groups = defaultdict(list)
    for r in rows:
        r.regret = minima.worst(r.prices)
        groups[r.feeds].append(r)

    winners = {k: _best(rows, fn) for k, fn in _criteria.items()}
    winners.update({"lcc." + k: min(v, key=_tie).uid for k, v in minima.witnesses.items()})
    criterion = join.policy["criterion"]
    value = _criteria[criterion]
    by_feeds = {"/".join(map(str, key)): _best(group, value) for key, group in groups.items()}
    return dict(selected=winners[criterion], winners=winners, best_cost=minima.costs,
                best_by_feeds=dict(sorted(by_feeds.items())),
                pareto_ids=[r.uid for r in front(rows)])
