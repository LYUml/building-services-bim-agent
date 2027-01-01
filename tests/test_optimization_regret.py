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


def test_equal_display_scores_need_not_be_joint_winners():
    goals = preferences()["objectives"]
    data = [dict(id="a", metrics=dict(energy=10**16 + 1, margin=0)),
            dict(id="b", metrics=dict(energy=0, margin=-(10**16)))]
    regret = Regret(data, goals)
    ranked = regret.rank(data)
    assert ranked[0]["score"] == ranked[1]["score"]
    assert regret.optimal_ids(ranked) == ["b"]


def test_integer_and_float_with_equal_binary_values_have_distinct_decimal_losses():
    x = 1e23
    assert x == int(x) and int(x) != 10**23
    goals = preferences()["objectives"]
    for order in ((x, int(x)), (int(x), x)):
        rows = [dict(id=type(v).__name__, metrics=dict(energy=v, margin=0)) for v in order]
        regret = Regret(rows, goals)
        assert {r["id"]: regret.loss(r) for r in rows} == {"int": 0, "float": 10**23 - int(x)}
        assert regret.optimal_ids(regret.rank(rows)) == ["int"]

    class Mixed(Study):
        variables = {"layout": ["A", "B"]}

        def evaluate(self, choices):
            a = choices["layout"] == "A"
            return dict(metrics=dict(energy=x if a else int(x), margin=int(a)), failures=[], details={})

    policy = ledger()["policy"]
    data = dict(solve(policy, Mixed()), policy=policy, inputs={}, evaluator="air",
                schema="bsa.optimization-result/1")
    result = decision._rank(data, preferences(), decision._history(data), benchmark_budget=2, compare_to="C00001")
    assert result["pareto_ids"] == ["C00002", "C00001"]
    assert result["selection"]["score"] == 1
    assert result["attainment"]["objectives"]["energy"]["witness_id"] == "C00002"
    assert result["selected_minus_baseline"]["energy"] == int(x) - 10**23
    assert result["effects"]["metrics"]["energy"]["change"] == int(x) - 10**23
    assert result["benchmark"]["score_gap"] == 0


def test_regret_only_needs_reportable_gaps_not_reportable_absolute_levels():
    data = ledger()
    prefs = preferences()
    prefs["fixed_choices"] = {"layout": "B"}
    prefs["objectives"]["energy"]["scale"] = 1e-310
    result = decision._rank(data, prefs, decision._history(data))
    assert result["selected_id"] == "C00002"
    assert result["regret"]["scaled_gaps"] == {"energy": 0, "margin": 0}
    assert result["selection"]["score"] == 0
    for budget in range(1, 6):
        sample = decision._rank(data, prefs, decision._history(data), benchmark_budget=budget)
        assert sample["benchmark"]["selected_id"] == ("C00002" if budget >= 2 else None)
        assert sample["benchmark"]["score_gap"] == (0 if budget >= 2 else None)
        json.dumps(sample, allow_nan=False)
    with pytest.raises(ValueError, match="Invalid objective scaling"):
        decision._rank(data, dict(prefs, criterion="weighted_sum"), decision._history(data))


def test_overflowing_queue_priorities_preserve_order_and_reportable_losses():
    class Branches(Study):
        variables = {"layout": list("ABCDE"), "feed": list("123")}
        baseline = {"layout": "C", "feed": "2"}

        def evaluate(self, choices):
            distance = abs(ord(choices["layout"]) - ord("C")) + abs(int(choices["feed"]) - 2)
            return dict(metrics=dict(energy=47 + distance, margin=47), failures=[], details={})

    policy = ledger()["policy"]
    policy["search"]["max_evaluations"] = 15
    data = dict(solve(policy, Branches()), policy=policy, inputs={}, evaluator="air",
                schema="bsa.optimization-result/1")
    domain = decision._history(data)
    prefs = preferences()
    # Multiplying both priorities by the same factor preserves their ordering.
    # Each row gives opposite infinities in binary64. Only the baseline cancels.
    extreme = deepcopy(prefs)
    for goal in extreme["objectives"].values():
        goal["scale"] = 1e-310
    for budget in range(1, 16):
        normal = decision._rank(data, prefs, domain, benchmark_budget=budget)
        scaled = decision._rank(data, extreme, domain, benchmark_budget=budget)
        assert scaled["benchmark"] == normal["benchmark"]


def test_unreportable_sample_loss_is_still_rejected():
    data = ledger()
    prefs = preferences()
    prefs["objectives"]["energy"].update(sense="max", scale=1e-310)
    # C dominates the other feasible rows. Its full-front regret is zero,
    # but the one-trial baseline has a real loss of 100 / 1e-310.
    domain = decision._history(data)
    assert decision._rank(data, prefs, domain)["selected_id"] == "C00003"
    with pytest.raises(ValueError, match="outside the reportable range"):
        decision._rank(data, prefs, domain, benchmark_budget=1)
