"""No optional engines required to check the decision layer."""

import itertools
import random
import unittest

from bsa.optimization import solve


def goal(sense, unit):
    return dict(sense=sense, unit=unit, scale=1, weight=1)


def policy(method="exact", limit=100):
    return dict(
        source="Algorithm regression only",
        search=dict(method=method, max_evaluations=limit),
        objectives={"cost": goal("min", "points"), "utility": goal("max", "points")},
        constraints=[dict(metric="height", op="<=", value=3, unit="m", source="test boundary")],
    )


class Catalogue:
    variables = {"a": ["0", "1", "2", "3"], "b": ["0", "1", "2"]}
    baseline = {"a": "1", "b": "1"}
    units = {"cost": "points", "utility": "points", "height": "m"}

    def evaluate(self, x):
        a, b = int(x["a"]), int(x["b"])
        return dict(metrics=dict(cost=a, utility=b, height=a + b),
                    failures=["test gate"] if b == 2 else [], details={})


class SearchTests(unittest.TestCase):
    def test_regression_against_independent_all_pairs_oracle(self):
        rng = random.Random(3124)
        for i in range(30):
            cat = Catalogue()
            data = {point: dict(metrics=dict(cost=rng.randrange(4), utility=rng.randrange(4),
                                             height=rng.randrange(5)),
                                failures=["blocked"] if rng.randrange(6) == 0 else [], details={})
                    for point in itertools.product(*cat.variables.values())}
            cat.evaluate = lambda x: data[x["a"], x["b"]]
            valid = {k: (v["metrics"]["cost"], -v["metrics"]["utility"]) for k, v in data.items()
                     if not v["failures"] and v["metrics"]["height"] <= 3}
            front = {k for k, (a, b) in valid.items()
                     if not any(c <= a and d <= b and c + d < a + b for c, d in valid.values())}
            for method in ("exact", "adaptive"):
                r = solve(policy(method), cat)
                self.assertTrue(r["search_complete"])
                self.assertEqual(len(valid), r["feasible_count"])
                self.assertEqual(r["candidates"][0]["choices"], cat.baseline)
                points = {row["id"]: tuple(row["choices"].values()) for row in r["candidates"]}
                self.assertEqual(set(points.values()), set(data))
                self.assertEqual({points[j] for j in r["pareto_ids"]}, front)
                self.assertEqual(sum(valid[points[r["selected_id"]]]), min(map(sum, valid.values())))

    def test_feedback_affects_sequence_and_partial_result_has_no_global_claim(self):
        p = policy("adaptive", 4)
        cat = Catalogue()
        original = solve(p, cat)
        self.assertEqual(original, solve(p, cat))
        self.assertFalse(original["search_complete"])
        self.assertEqual(original["stop"], "budget_exhausted")
        self.assertEqual(original["evaluated_count"], 4)
        self.assertEqual(original["candidates"][2]["parent"], "C00001")
        p["objectives"]["cost"]["sense"] = "max"
        revised = solve(p, cat)
        self.assertEqual(revised["candidates"][2]["parent"], "C00002")
        self.assertNotEqual(original["candidates"][2]["choices"], revised["candidates"][2]["choices"])

    def test_no_feasible_and_ties(self):
        p = policy("adaptive")
        p["constraints"][0].update(op=">=", value=9)
        r = solve(p, Catalogue())
        self.assertFalse(r["pareto_ids"])
        self.assertIsNone(r["selected_id"])
        self.assertIsNone(r["selected_minus_baseline"])
        cat = Catalogue()
        cat.evaluate = lambda x: dict(metrics=dict(cost=1, utility=1, height=1), failures=[], details={})
        r = solve(policy(), cat)
        self.assertEqual(len(r["pareto_ids"]), 12)
        self.assertEqual(r["selected_id"], r["baseline_id"])

    def test_reject_invalid_requests_and_incomplete_metrics(self):
        for bad in (1, True, 10001):
            with self.assertRaises(ValueError):
                solve(policy(limit=bad), Catalogue())
        for field, value in (("unit", "Pa"), ("sense", "lower"), ("scale", 0), ("weight", False)):
            p = policy()
            p["objectives"]["cost"][field] = value
            with self.assertRaises(ValueError):
                solve(p, Catalogue())
        for value in (None, False, float("nan"), float("inf"), "1"):
            with self.assertRaises(ValueError):
                solve(policy(), Catalogue(), lambda uid, x: dict(
                    metrics=dict(height=1, cost=value, utility=2), failures=[], details={}))
        with self.assertRaisesRegex(ValueError, "Metrics"):
            solve(policy(), Catalogue(), lambda uid, x: dict(metrics={}, failures=[], details={}))

    def test_large_product_never_materialized(self):
        cat = Catalogue()
        cat.variables = {str(i): ["1", "2", "3"] for i in range(64)}
        cat.baseline = dict.fromkeys(cat.variables, "1")
        cat.evaluate = lambda x: dict(metrics=dict(cost=1, utility=1, height=0), failures=[], details={})
        result = solve(policy("adaptive", 10), cat)
        self.assertEqual(result["space_size"], 3 ** 64)
        self.assertEqual(len(result["candidates"]), 10)
