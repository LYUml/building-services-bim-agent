"""Stable decisions, Pareto ties and scenario opportunity costs."""

from itertools import groupby
from operator import attrgetter


def front(rows):
    """Keep all ties on the two-dimensional cost and annual energy frontier."""
    ordered = sorted(rows, key=lambda row: (row.lcc, row.kwh, row.ids))
    best = float("inf")
    for (_, use), group in groupby(ordered, key=attrgetter("lcc", "kwh")):
        if use < best:
            best = use
            yield from group


def rank(join):
    rows = join.eligible
    if not rows:
        return dict(selected=None, winners={}, best_cost={}, best_by_feeds={}, pareto_ids=[])

    def best(function):
        return min(rows, key=lambda r: (function(r), r.lcc, r.kwh, r.capital, r.ids))

    cases = {k: best(lambda row: row.prices[k]) for k in join.book.scenarios}
    low = {k: row.prices[k] for k, row in cases.items()}
    for r in rows:
        r.regret = max(v - low[k] for k, v in r.prices.items())

    decision = {
        "weighted": attrgetter("weighted"), "capital": attrgetter("capital"),
        "electricity": attrgetter("kwh"), "minimax_regret": attrgetter("regret"),
    }
    winners = {k: best(fn).uid for k, fn in decision.items()}
    winners.update({"lcc." + k: v.uid for k, v in cases.items()})
    criterion = join.policy["criterion"]
    value = decision[criterion]
    by_feeds = {}
    for r in rows:
        label = "/".join(map(str, r.feeds))
        entry = (value(r), r.lcc, r.kwh, r.capital, r.ids, r.uid)
        if label not in by_feeds or entry < by_feeds[label]:
            by_feeds[label] = entry
    return dict(selected=winners[criterion], winners=winners, best_cost=low,
                best_by_feeds={key: by_feeds[key][-1] for key in sorted(by_feeds)},
                pareto_ids=[r.uid for r in front(rows)])
