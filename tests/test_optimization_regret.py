"""Compare minimax decisions with direct preference and alternative enumeration."""

from copy import deepcopy
from fractions import Fraction
from itertools import product
import json
import random

import pytest

from bsa.optimization import decision, solve
from bsa.optimization.regret import Regret, as_score
from bsa.readback.codec import dump_json
from bsa.source_refs import file_hash


class Study:
    variables = {"layout": list("ABCDE")}
    baseline = {"layout": "A"}
    units = {"energy": "kWh", "margin": "Pa"}

    def evaluate(self, choices):
        key = choices["layout"]
        pair = {"A": (0, 0), "B": (47, 40), "C": (100, 100), "D": (0, 100), "E": (47, 40)}[key]
        return dict(metrics=dict(zip(self.units, pair, strict=True)),
                    failures=["Equipment infeasible"] if key == "D" else [], details={})


def preferences():
    return dict(
        schema="bsa.decision/1", source="Priority uncertainty example", criterion="minimax_regret",
        objectives=dict(energy=dict(unit="kWh", weight=1, scale=1, sense="min"),
                        margin=dict(unit="Pa", weight=1, scale=1, sense="max")),
        additional_constraints=[],
    )


def ledger(method="exact", n=5):
    p = dict(search=dict(method=method, max_evaluations=n), source="Test",
             objectives=preferences()["objectives"], constraints=[])
    return dict(solve(p, Study()), policy=p, evaluator="air", inputs={}, schema="bsa.optimization-result/1")


def test_maximum_loss_can_prefer_an_unsupported_design_and_keep_exact_ties(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    root = tmp_path / "observations"
    root.mkdir()
    data = ledger()
    dump_json(root / "search.json", data)
    digest = file_hash(root / "search.json")
    dump_json(root / "manifest.json", dict(inputs={}, artifacts={"search.json": digest}))
    path = tmp_path / "preferences.json"
    prefs = preferences()
    dump_json(path, prefs)
    r = decision.reselect(root, path, benchmark_budget=2)
    assert r["ranking"] == "minimax_regret"
    assert r["original_selected_id"] == "C00001" and r["selected_id"] == "C00002"
    assert r["selection"]["score"] == 60 and r["exchange_rates"] is None
    assert r["pareto_ids"] == ["C00002", "C00005", "C00001", "C00003"]
    assert r["regret"]["efficient_optimal_ids"] == ["C00002", "C00005"]
    assert r["regret"]["worst_objectives"] == ["margin"]
    assert r["regret"]["scaled_gaps"] == {"energy": 47, "margin": 60}
    # Only A and B are revealed. In this subset the worst loss is 40 for A and 47 for B.
    # C would flip the choice, so neither the next visit nor the pick may see it early.
    b = r["benchmark"]
    assert b["first_optimal_trial"] == 2 and b["selected_id"] == "C00001"
    assert b["score_gap"] == 40 and b["uniform_optimum_probability"] == 0.5
    b = decision.reselect(root, path, benchmark_budget=5)["benchmark"]
    assert b["selected_id"] == "C00002" and b["score_gap"] == 0
    assert file_hash(root / "search.json") == digest
    path.write_text(json.dumps(dict(prefs, criterion="weighted_sum")))
    assert decision.reselect(root, path)["exchange_rates"]["unsupported_ids"] == ["C00002", "C00005"]
    for invalid in [dict(prefs, criterion=None), dict(prefs, criterion=True), dict(prefs, criterion="unknown"),
                    dict(prefs, priority_order=["margin", "energy"])]:
        path.write_text(json.dumps(invalid))
        with pytest.raises(ValueError, match="criterion"):
            decision.reselect(root, path)


def test_limits_fixed_choices_partial_scope_and_absent_design():
    data = ledger()
    original = deepcopy(data)
    domain = decision._history(data)
    prefs = preferences()
    prefs["additional_constraints"] = [dict(metric="margin", unit="Pa", op=">=", value=40, source="Test")]
    r = decision._rank(data, prefs, domain, benchmark_budget=1)
    assert r["selected_id"] == "C00003" and r["selection"]["score"] == 53
    assert r["benchmark"]["selected_id"] is None and r["benchmark"]["score_gap"] is None
    for choice, uid in [("B", "C00002"), ("D", None)]:
        prefs["fixed_choices"] = {"layout": choice}
        r = decision._rank(data, prefs, domain, benchmark_budget=5)
        assert r["selected_id"] == r["benchmark"]["selected_id"] == uid
        assert r["regret"]["efficient_optimal_ids"] == ([uid] if uid else [])
        assert r["regret"]["scaled_gaps"] == (dict(energy=0, margin=0) if uid else {})
    assert data == original
    sample = ledger("adaptive", 2)
    r = decision._rank(sample, preferences(), decision._history(sample))
    assert r["selected_id"] == "C00001" and r["selection"]["score"] == 40
    assert r["front_scope"] == r["attainment"]["scope"] == "evaluated_candidates_only"


def test_against_direct_pairwise_losses_and_priority_combinations():
    rng = random.Random(886)
    weights = [tuple(Fraction(v, 4) for v in p) for p in product(range(5), repeat=3) if sum(p) == 4]
    for _ in range(40):
        goals = {k: dict(sense=rng.choice(("min", "max")), weight=rng.randint(1, 5), scale=rng.randint(1, 5))
                 for k in "abc"}
        rows = [dict(id=str(i), metrics={k: rng.randint(-5, 5) for k in goals}) for i in range(rng.randint(2, 8))]

        def signed(row):
            return tuple(Fraction(row["metrics"][k] * g["weight"], g["scale"]) * (1 if g["sense"] == "min" else -1)
                         for k, g in goals.items())

        costs = {r["id"]: signed(r) for r in rows}
        front = [r for r in rows if not any(a != signed(r) and all(x <= y for x, y in zip(a, signed(r), strict=True))
                                            for a in costs.values())]
        regret = Regret(front, goals)
        oracle = {}
        for uid, x in costs.items():
            oracle[uid] = max(sum(p[i] * (x[i] - y[i]) for i in range(3)) for p in weights for y in costs.values())
        assert min(regret.loss(r) for r in front) == min(oracle.values())
        assert all(regret.loss(r) == oracle[r["id"]] for r in rows)
        assert [r["id"] for r in regret.rank(front)] == sorted((r["id"] for r in front),
                                                                key=lambda k: (oracle[k], k))


def test_exact_ratios_before_report_rounding():
    goals = preferences()["objectives"]
    goals["energy"].update(weight=0.1, scale=0.3)
    data = [dict(id="A", metrics=dict(energy=0, margin=0)), dict(id="B", metrics=dict(energy=0.3, margin=0.1))]
    regret = Regret(data, goals)
    assert regret.optimal_ids(regret.rank(data)) == ["A", "B"]
    for value in (Fraction(10**500), Fraction(1, 10**500)):
        with pytest.raises(ValueError, match="range"):
            as_score(value)
