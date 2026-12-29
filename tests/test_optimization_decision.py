"""Changing priorities must not change observed values, coverage or hard exclusions."""

from copy import deepcopy
from itertools import combinations, product
import json
import random

import pytest

from bsa.optimization import decision, solve
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash


class Model:
    units = dict(energy="kWh", cost="units", margin="Pa")
    variables = {"size": list("ABCDE")}
    baseline = {"size": "A"}

    def evaluate(self, choices):
        # B is dominated by A on the original objective. D and E fail separate gates.
        size = choices["size"]
        kwh, cost, margin = {"A": (3, 5, 4), "B": (4, 2, 6), "C": (7, 2, 8),
                             "D": (2, 1, 2), "E": (1, 0, 9)}[size]
        return dict(metrics=dict(energy=kwh, cost=cost, margin=margin),
                    failures=["Rated limit"] if size == "E" else [], details={})


def bound(value):
    return dict(metric="margin", op=">=", value=value, unit="Pa", source="Hypothetical test threshold")


def objective(name, sense="min"):
    return {name: dict(sense=sense, scale=1, weight=1, unit=Model.units[name])}


def preferences(minimum=3):
    return dict(schema="bsa.decision/1", objectives=objective("cost"), source="Cost sensitivity",
                additional_constraints=[bound(minimum)])


def ledger(model, method="exact", limit=5):
    policy = dict(source="Test", objectives=objective("energy"), constraints=[bound(3)],
                  search=dict(method=method, max_evaluations=limit))
    return dict(solve(policy, model), policy=policy, schema="bsa.optimization-result/1",
                evaluator="air", inputs={})


@pytest.fixture
def saved(tmp_path, monkeypatch):
    root = tmp_path / "example"
    root.mkdir()
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    dump_json(root / "search.json", ledger(Model()))
    dump_json(root / "manifest.json", dict(inputs={}, artifacts={"search.json": file_hash(root / "search.json")}))
    path = tmp_path / "decision.json"
    dump_json(path, preferences())
    return root, path


def test_recover_dominated_alternatives_keep_ties_and_original_exclusions(saved):
    root, path = saved
    before = {f: f.read_bytes() for f in root.iterdir()}
    r = decision.reselect(root, path)
    assert r["original_selected_id"] == "C00001" and r["selected_id"] == "C00002"
    assert r["pareto_ids"] == ["C00002", "C00003"]
    assert r["original_feasible_count"] == r["feasible_count"] == 3
    assert r["selected_minus_baseline"] == dict(energy=1, cost=-3, margin=2)
    assert r["recalculated_count"] == 0 and r["design_accepted"] is False
    assert {f: f.read_bytes() for f in root.iterdir()} == before
    for limit, target in ((0, "C00002"), (7, "C00003"), (9, None)):
        path.write_text(json.dumps(preferences(limit)))
        r = decision.reselect(root, path)
        assert r["selected_id"] == target
    assert not r["selection"] and not r["selected_minus_baseline"]
    assert r["reference_failures"]["C00001"]["additional"]


def test_reject_tampering_even_if_someone_updates_inventory(saved):
    root, path = saved
    ledger_path = root / "search.json"
    report = load_json(ledger_path)
    report["candidates"][3].update(failures=[], feasible=True)
    ledger_path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="artifacts"):
        decision.reselect(root, path)
    receipt = root / "manifest.json"
    receipt.write_text(json.dumps(dict(inputs={}, artifacts={"search.json": file_hash(ledger_path)})))
    with pytest.raises(ValueError, match="constraint"):
        decision.reselect(root, path)


def test_fixed_choices_apply_to_full_and_limited_search(saved):
    root, path = saved
    for size, expected in (("A", "C00001"), ("B", "C00002"), ("C", "C00003"), ("D", None), ("E", None)):
        path.write_text(json.dumps(dict(preferences(), fixed_choices={"size": size})))
        r = decision.reselect(root, path, benchmark_budget=5)
        assert r["selected_id"] == r["benchmark"]["selected_id"] == expected
        assert r["feasible_count"] == r["benchmark"]["feasible_count"] == int(bool(expected))
        assert r["eligible_by_option"]["size"] == {k: int(k == size and bool(expected)) for k in "ABCDE"}
        assert r["additional_exclusion_counts"]["fixed choice size = " + size] == (2 if expected else 3)
    for invalid in (None, [], {"other": "A"}, {"size": ["A"]}, {"size": "X"}, {"size": 1}):
        path.write_text(json.dumps(dict(preferences(), fixed_choices=invalid)))
        with pytest.raises(ValueError, match="Fixed choices"):
            decision.reselect(root, path)
    with pytest.raises(ValueError, match="roomair"):
        decision.reselect(root, indoor_height_model=path)


def test_ideal_values_include_ties_and_maximization(saved):
    root, path = saved
    goals = objective("energy") | objective("margin", "max")
    path.write_text(json.dumps(dict(preferences(), objectives=goals)))
    audit = decision.reselect(root, path)["attainment"]
    assert audit["scope"] == "finite_catalogue" and audit["status"] == "trade_off"
    assert audit["joint_best_ids"] == []
    assert audit["objectives"]["energy"] == dict(sense="min", unit="kWh", best_value=3, witness_id="C00001",
                                                 selected_shortfall=1)
    assert audit["objectives"]["margin"] == dict(sense="max", unit="Pa", best_value=8, witness_id="C00003",
                                                 selected_shortfall=2)
    path.write_text(json.dumps(preferences()))
    audit = decision.reselect(root, path)["attainment"]
    assert audit["status"] == "joint_best" and audit["joint_best_ids"] == ["C00002", "C00003"]
    path.write_text(json.dumps(preferences(10)))
    assert decision.reselect(root, path)["attainment"]["status"] == "no_eligible_design"
    data = ledger(Model(), "adaptive", 1)
    partial = decision._rank(data, dict(preferences(), objectives=goals), decision._history(data))
    assert partial["attainment"]["status"] == "joint_best"
    assert partial["attainment"]["scope"] == "evaluated_candidates_only"


def test_lexicographic_priorities_and_budget_feedback(saved):
    root, path = saved
    # B and C tie on cost. Use the larger margin as the second priority.
    goals = objective("cost") | objective("margin", "max")
    goals["cost"]["weight"] = 1e-8
    prefs = dict(preferences(), objectives=goals, priority_order=["cost", "margin"])
    path.write_text(json.dumps(prefs))
    for n, uid, gap in [(1, "C00001", "cost"), (2, "C00002", "margin"), (5, "C00003", None)]:
        r = decision.reselect(root, path, benchmark_budget=n)
        assert r["ranking"] == "lexicographic" and r["selected_id"] == "C00003"
        assert r["exchange_rates"] is None and r["selection"]["score"] is None
        assert r["benchmark"]["selected_id"] == uid
        assert r["benchmark"]["score_gap"] is None and r["benchmark"]["first_differing_priority"] == gap
    goals["margin"]["sense"] = "min"
    path.write_text(json.dumps(prefs))
    assert decision.reselect(root, path)["selected_id"] == "C00002"
    path.write_text(json.dumps(dict(prefs, priority_order=["margin", "cost"])))
    assert decision.reselect(root, path)["selected_id"] == "C00001"
    for invalid in (None, [], "cost", ["cost"], ["cost", "cost"], ["cost", "new"], ["cost", {}]):
        path.write_text(json.dumps(dict(prefs, priority_order=invalid)))
        with pytest.raises(ValueError, match="Priority order"):
            decision.reselect(root, path)


def test_exported_preferences_are_bound_to_source_ledger(saved):
    root, path = saved
    digest = file_hash(root / "search.json")
    path.write_text(json.dumps(dict(preferences(), ledger_sha256=digest)))
    assert decision.reselect(root, path)["ledger_sha256"] == digest
    path.write_text(json.dumps(dict(preferences(), ledger_sha256="0"*64)))
    with pytest.raises(ValueError, match="different optimization ledger"):
        decision.reselect(root, path)


def test_partial_search_remains_partial_and_input_cannot_override_search():
    data = ledger(Model(), "adaptive", 2)
    p = preferences(0)
    p["objectives"] = objective("margin", "max")
    domain = decision._history(data)
    r = decision._rank(data, p, domain)
    assert r["evaluated_count"] == 2 and r["space_size"] == 5
    assert r["front_scope"] == "evaluated_candidates_only" and not r["search_complete"]
    assert r["selected_id"] == "C00002"
    with pytest.raises(ValueError, match="complete catalogue"):
        decision._rank(data, p, domain, benchmark_budget=1)
    for bad in (dict(p, schema="other"), dict(p, search={}), dict(p, additional_constraints=None),
                dict(p, additional_constraints=[dict(bound(3), unit="m")])):
        with pytest.raises(ValueError):
            decision._rank(data, bad, domain)
    data["candidates"][1]["parent"] = None
    with pytest.raises(ValueError, match="history"):
        decision._history(data)


def test_search_budget_preserves_original_exclusions_and_counts_ties(saved):
    root, path = saved
    limited = decision.reselect(root, path, benchmark_budget=1)["benchmark"]
    assert limited["selected_id"] == "C00001" and limited["reference_selected_id"] == "C00002"
    assert limited["score_gap"] == 3 and limited["selected_minus_reference"]["energy"] == -1
    assert limited["first_optimal_trial"] is None and limited["uniform_optimum_probability"] == 0
    tied = decision.reselect(root, path, benchmark_budget=2)["benchmark"]
    assert tied["first_feasible_trial"] == 1 and tied["first_optimal_trial"] == 2
    assert tied["recovered_pareto_ids"] == ["C00002"] and tied["reference_pareto_count"] == 2
    assert tied["score_gap"] == 0 and tied["uniform_optimum_probability"] == .5
    complete = decision.reselect(root, path, benchmark_budget=5)["benchmark"]
    assert complete["uniform_optimum_probability"] == 1 and complete["feasible_count"] == 3
    assert complete["trial_ids"] == [f"C{i:05d}" for i in range(1, 6)]
    assert decision.reselect(root, benchmark_budget=1)["benchmark"]["uniform_optimum_probability"] == 1

    path.write_text(json.dumps(preferences(7)))
    empty = decision.reselect(root, path, benchmark_budget=2)["benchmark"]
    assert empty["reference_selected_id"] == "C00003" and empty["selected_id"] is None
    assert empty["first_feasible_trial"] is None and empty["score_gap"] is None
    path.write_text(json.dumps(preferences(9)))
    none = decision.reselect(root, path, benchmark_budget=5)["benchmark"]
    assert none["uniform_optimum_probability"] is None and none["reference_selected_id"] is None
    for value in [0, False, -1, 6, 2.1]:
        with pytest.raises(ValueError, match="benchmark budget"):
            decision.reselect(root, benchmark_budget=value)


def test_uniform_baseline_comparison_against_all_subsets():
    from bsa.optimization.benchmark import _chance

    for n in range(1, 10):
        for budget, targets in product(range(1, n + 1), range(n)):
            hit = [any(i < targets for i in sample) for sample in combinations(range(n - 1), budget - 1)]
            assert _chance(n, budget, targets) == sum(hit) / len(hit)


def test_budget_recreates_real_adaptive_order_by_design_instead_of_trial_number():
    model = Model()
    model.baseline = {"size": "C"}
    full = ledger(model)
    limited = ledger(model, "adaptive", 4)
    domain = decision._history(full)
    prefs = dict(schema="bsa.decision/1", source="replay", objectives=objective("energy"),
                 additional_constraints=[])
    audit = decision._rank(full, prefs, domain, benchmark_budget=4)["benchmark"]
    index = {r["id"]: r for r in full["candidates"]}
    assert [index[uid]["choices"] for uid in audit["trial_ids"]] == [r["choices"] for r in limited["candidates"]]
    assert audit["trial_ids"] != [r["id"] for r in limited["candidates"]]
    assert audit["feasible_count"] == limited["feasible_count"]


def test_intersections_and_mixed_preferences_match_direct_comparison():
    rng = random.Random(831)
    for method, limit in product(("exact", "adaptive"), (5, 10)):
        model = Model()
        for _ in range(12):
            points = {k: dict(energy=rng.randrange(10), cost=rng.randrange(8), margin=rng.randrange(8))
                      for k in model.variables["size"]}
            model.evaluate = lambda x: dict(metrics=points[x["size"]], failures=[], details={})
            data = ledger(model, method, limit)
            before = deepcopy(data)
            pref = preferences(rng.randrange(7))
            pref["objectives"].update(objective("margin", "max"))
            r = decision._rank(data, pref, decision._history(data))
            threshold = max(3, pref["additional_constraints"][0]["value"])
            eligible = {x["id"]: (x["metrics"]["cost"], -x["metrics"]["margin"])
                        for x in data["candidates"] if x["metrics"]["margin"] >= threshold}
            expected = [k for k, (c, m) in eligible.items()
                        if not any(a <= c and b <= m and a+b < c+m for a, b in eligible.values())]
            assert r["pareto_ids"] == sorted(expected, key=lambda k: (sum(eligible[k]), k))
            assert before == data
