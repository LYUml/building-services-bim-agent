"""Worst loss against an informed choice over all mixtures of stated priorities."""

from fractions import Fraction


def _ratio(value):
    return Fraction(str(value))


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
        for key, goal in sorted(objectives.items()):
            minimize = goal["sense"] == "min"
            direction = 1 if minimize else -1
            self.factor[key] = direction * _ratio(goal["weight"]) / _ratio(goal["scale"])
            if front:
                best = (min if minimize else max)(row["metrics"][key] for row in front)
                self.ideal[key] = _ratio(best)

    def gaps(self, row):
        return {key: (_ratio(row["metrics"][key]) - best) * self.factor[key]
                for key, best in self.ideal.items()}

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
        return [r["id"] for r in ranked if self.loss(r) == best]

    def summary(self, ranked):
        parts = self.gaps(ranked[0]) if ranked else {}
        worst = max(parts.values(), default=None)
        return dict(
            uncertainty="simplex_over_scaled_objectives",
            efficient_optimal_ids=self.optimal_ids(ranked),
            scaled_gaps={k: as_score(v) for k, v in parts.items()},
            worst_objectives=[k for k, v in parts.items() if v == worst],
        )
