"""Check every compatible combination in bounded numeric blocks before MILP presolve."""

from collections import defaultdict
from math import isclose

import numpy as np


def _blocks(model, size=256):
    """Rebuild feed groups from the independent MILP columns and geometry constraints."""
    water = defaultdict(list)
    for i, w in enumerate(model.water, len(model.pairs)):
        water[w.geometry].append((w.metrics["source_count"], i))
    for allowed, indices in model.groups.items():
        pumps, pairs = defaultdict(list), defaultdict(list)
        for key in sorted(allowed):
            for feed, column in water[key]:
                pumps[feed].append(column)
        for column in indices:
            a, e = model.pairs[column]
            pairs[a.metrics["source_count"], e.metrics["source_count"]].append(column)
        for (a, e), rows in pairs.items():
            for w, columns in pumps.items():
                for i in range(0, len(rows), size):
                    for j in range(0, len(columns), size):
                        yield (f"{a}/{w}/{e}", np.asarray(rows[i:i + size])[:, None],
                               np.asarray(columns[j:j + size]))


def check(model, value):
    """Use hourly import sums and coincident peaks, without consulting dominance or its supports."""
    policy = model.join.policy
    budget = policy["capital_budget"]
    minimum = dict.fromkeys(model.objectives, float("inf"))
    by_feeds = {}
    coordinated = eligible = 0
    for feeds, pairs, water in _blocks(model):
        def project(vector):
            return vector[pairs] + vector[water]

        capital = project(model.objectives["capital"])
        keep = np.isfinite(capital)
        if not keep.all():
            raise ValueError("Nonfinite capital in independent coordination check")
        coordinated += capital.size
        if budget is not None:
            keep &= capital <= budget
        if not keep.any():
            continue
        eligible += int(keep.sum())
        peak = np.maximum(project(model.rows[0]), project(model.rows[1]))
        worst = np.zeros_like(peak)
        for key, vector in model.objectives.items():
            if key == "minimax_regret":
                continue
            amount = project(vector) + vector[-2] * peak
            if key.startswith("lcc."):
                np.maximum(worst, amount - model.decision["best_cost"][key[4:]], out=worst)
            _update(key, amount, minimum, keep, by_feeds, feeds, policy["criterion"])
        _update("minimax_regret", worst, minimum, keep, by_feeds, feeds, policy["criterion"])
    counts = model.join.counts
    if (coordinated, eligible) != (counts["coordinated"], counts["eligible"]):
        raise ValueError("Full product disagrees with coordination or budget counts")
    if not eligible:
        minimum = {}
    rows = {r.uid: r for r in model.join.eligible}
    _compare(minimum, model.decision["winners"], lambda k, uid: value(rows[uid], k))
    _compare(by_feeds, model.decision["best_by_feeds"], lambda k, uid: value(rows[uid], policy["criterion"]))
    return dict(coordinated=coordinated, eligible=eligible, minima=minimum, best_by_feeds=by_feeds)


def _update(key, values, minima, keep, groups, feeds, criterion):
    low = float(np.min(values, initial=np.inf, where=keep))
    if not np.isfinite(low):
        raise ValueError("Nonfinite objective in independent coordination check")
    minima[key] = min(minima[key], low)
    if key == criterion:
        groups[feeds] = min(groups.get(feeds, low), low)


def _compare(minima, winners, value):
    if minima.keys() != winners.keys() or any(
            not isclose(low, value(k, winners[k]), abs_tol=1e-6, rel_tol=1e-10) for k, low in minima.items()):
        raise ValueError("Independent full-product objective or feed group disagrees with ranking")
