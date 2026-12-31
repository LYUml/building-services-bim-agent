"""Worst loss against an informed choice over all mixtures of stated priorities."""

from functools import lru_cache

from .tradeoffs import ratio, recorded


def _axis(best, factor):
    # Repeated readings share work only within this objective and decision.
    # An int and a float can compare equal but have different recorded decimals.
    @lru_cache(typed=True)
    def gap(value):
        return (ratio(value) - best) * factor

    return gap


def as_score(value):
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError("Regret is outside the reportable range. Adjust objective scales.") from exc
    if value and result == 0:
        raise ValueError("Regret is outside the reportable range. Adjust objective scales.")
    return result


class Regret:
    """For linear priorities on a simplex, a worst case puts all mass on one goal."""

    def __init__(self, front, objectives):
        self.ideal = {}
        self.factor = {}
        self._axes = {}
        for key, goal in sorted(objectives.items()):
            minimize = goal["sense"] == "min"
            direction = 1 if minimize else -1
            self.factor[key] = direction * ratio(goal["weight"]) / ratio(goal["scale"])
            if front:
                best = (min if minimize else max)(recorded(row["metrics"][key]) for row in front)
                self.ideal[key] = ratio(best)
                self._axes[key] = _axis(self.ideal[key], self.factor[key])

    def gaps(self, row):
        return {key: gap(row["metrics"][key]) for key, gap in self._axes.items()}

    def loss(self, row):
        return max(self.gaps(row).values())

    def rank(self, front):
        """Keep every efficient point. Use exact decimal ratios before the final ID tie break."""
        values = [(self.loss(row), row) for row in front]
        values.sort(key=lambda pair: (pair[0], pair[1]["id"]))
        return [dict(row, score=as_score(value)) for value, row in values]

    def optimal_ids(self, ranked):
        if not ranked:
            return []
        best = self.loss(ranked[0])
        # Exact losses are sorted. Two distinct losses can round to the same score.
        ids = []
        for row in ranked:
            if self.loss(row) != best:
                break
            ids.append(row["id"])
        return ids

    def summary(self, ranked):
        parts = self.gaps(ranked[0]) if ranked else {}
        worst = max(parts.values(), default=None)
        return dict(
            uncertainty="simplex_over_scaled_objectives",
            efficient_optimal_ids=self.optimal_ids(ranked),
            scaled_gaps={k: as_score(v) for k, v in parts.items()},
            worst_objectives=[k for k, v in parts.items() if v == worst],
        )
