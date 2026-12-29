"""Check the supporting slopes against all pairwise inequalities on finite examples."""

from fractions import Fraction
import random

import pytest

from bsa.optimization.tradeoffs import attainment, exchange_rates


def objectives(x="min", y="min"):
    return dict(a=dict(sense=x, weight=3, scale=2), b=dict(sense=y, weight=1, scale=4),
                fixed=dict(sense="min", weight=1, scale=1))


def rows(points):
    return [dict(id=str(i), metrics=dict(a=x, b=y, fixed=20)) for i, (x, y) in enumerate(points)]


def test_individual_bounds_on_the_front_match_full_catalogue_in_both_directions():
    rng = random.Random(1901)
    for _ in range(75):
        data = rows([(rng.randrange(6), rng.randrange(6)) for _ in range(rng.randrange(1, 25))])
        front = [r for r in data if not any(
            x["metrics"] != r["metrics"] and x["metrics"]["a"] <= r["metrics"]["a"]
            and x["metrics"]["b"] >= r["metrics"]["b"] for x in data)]
        goal = {k: dict(v, unit="m") for k, v in objectives(y="max").items()}
        report = attainment(front, goal, True)
        a = min(r["metrics"]["a"] for r in data)
        b = max(r["metrics"]["b"] for r in data)
        matches = [r["id"] for r in data if r["metrics"]["a"] == a and r["metrics"]["b"] == b]
        assert report["joint_best_ids"] == matches
        assert report["status"] == ("joint_best" if matches else "trade_off")
        for k, value in (("a", a), ("b", b), ("fixed", 20)):
            bound = report["objectives"][k]
            assert bound["best_value"] == value
            assert data[int(bound["witness_id"])]["metrics"][k] == value
            assert bound["selected_shortfall"] == abs(value - front[0]["metrics"][k])


def test_unsupported_ties_constant_goals_and_direction():
    points = [(0, 6), (1, 4), (1, 4), (2, 2), (3, 1.5), (4, 0)]
    r = exchange_rates(rows(points), objectives())
    assert r["current_rate"] == "6" and r["per_unit_improvement_in"] == "a"
    assert r["unsupported_ids"] == ["4"]
    assert r["ranges"] == [
        dict(ids=["5"], lower="0", upper="1", tie_only=False),
        dict(ids=["3"], lower="1", upper="2", tie_only=False),
        dict(ids=["1", "2"], lower="2", upper="2", tie_only=True),
        dict(ids=["0"], lower="2", upper=None, tie_only=False),
    ]
    assert exchange_rates(rows([(x, -y) for x, y in points]), objectives(y="max")) == r
    assert exchange_rates(rows([(-x, -y) for x, y in points]), objectives("max", "max")) == r
    assert exchange_rates([], objectives()) is None
    assert exchange_rates(rows(points[:1]), objectives()) is None
    data = rows(points)
    data[0]["metrics"]["fixed"] = 80
    assert exchange_rates(data, objectives()) is None


def test_all_pair_bounds_for_random_staircases():
    rng = random.Random(36)
    for _ in range(60):
        size = rng.randrange(2, 23)
        points = list(zip(sorted(rng.sample(range(50), size)),
                          sorted(rng.sample(range(50), size), reverse=True), strict=True))
        data = rows(points)
        rng.shuffle(data)
        result = exchange_rates(data, objectives())
        found = {entry["ids"][0]: entry for entry in result["ranges"]}
        for i, (x, y) in enumerate(points):
            lower = max([Fraction(y - b, a - x) for a, b in points if a > x] + [Fraction(0)])
            upper = min((Fraction(b - y, x - a) for a, b in points if a < x), default=None)
            if upper is not None and lower > upper:
                assert str(i) in result["unsupported_ids"] and str(i) not in found
            else:
                r = found[str(i)]
                assert float(r["lower"]) == pytest.approx(float(lower))
                if upper is None:
                    assert r["upper"] is None
                else:
                    assert float(r["upper"]) == pytest.approx(float(upper))
                assert r["tie_only"] == (lower == upper)
