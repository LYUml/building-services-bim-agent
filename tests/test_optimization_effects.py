"""Order averages must be reproducible from actual crossed observations, with no imputed cases."""

import asyncio
from copy import deepcopy
from itertools import permutations
import json
from math import fsum
import random
import subprocess
import sys
from types import SimpleNamespace

import pytest

from bsa.optimization import decision, solve
from bsa.optimization.effects import explain
from bsa.readback.codec import dump_json
from bsa.source_refs import file_hash


def study(n=3, *, reject=None):
    rng = random.Random(n)
    names = [f"x{i}" for i in reversed(range(n))]
    model = SimpleNamespace(variables={k: ["A", "B"] for k in names}, baseline=dict.fromkeys(names, "A"),
                            units=dict(energy="kWh", area="m2", constant="m"))
    policy = dict(source="Interaction example", constraints=[], search=dict(method="exact", max_evaluations=2**n),
                  objectives=dict(energy=dict(scale=1, sense="min", weight=1, unit="kWh")))

    def evaluate(x):
        changed = [k for k in names if x[k] == "B"]
        energy = 300 - 10 * len(changed) + rng.random()
        metrics = dict(energy=energy, area=sum(int(k[1:]) + 1 for k in changed) ** 2, constant=1)
        return dict(metrics=metrics, failures=["Rejected"] if changed == reject else [], details={})

    model.evaluate = evaluate
    return dict(solve(policy, model), policy=policy, schema="bsa.optimization-result/1", evaluator="air", inputs={})


def compare(saved, ref="C00001", fixed=None, limits=None, blocked=None):
    request = dict(schema="bsa.decision/1", source="test", objectives=saved["policy"]["objectives"],
                   fixed_choices=fixed or {}, additional_constraints=limits or [])
    return decision._rank(saved, request, decision._history(saved), exclusions=blocked, compare_to=ref)


@pytest.mark.parametrize("n", range(1, 7))
def test_all_permutations_with_interactions_and_negative_changes(n):
    saved = study(n)
    initial = deepcopy(saved)
    result = compare(saved)
    assert saved == initial
    effects = result["effects"]
    assert effects["status"] == "complete" and effects["selected_id"] == saved["selected_id"]
    assert effects["eligible_count"] == effects["required_count"] == 2**n
    names = [f"x{i}" for i in range(n)]
    lookup = {frozenset(k for k, v in r["choices"].items() if v == "B"): r for r in saved["candidates"]}
    for i, uid in enumerate(effects["candidate_ids_by_mask"]):
        assert lookup[frozenset(k for bit, k in enumerate(names) if i & (1 << bit))]["id"] == uid
    for k, metric in effects["metrics"].items():
        steps = {x: [] for x in names}
        for order in permutations(names):
            first = frozenset()
            for x in order:
                second = first | {x}
                steps[x].append(lookup[second]["metrics"][k] - lookup[first]["metrics"][k])
                first = second
        for x, values in steps.items():
            assert len(values) == effects["order_count"]
            observed = metric["by_variable"][x]
            assert observed["mean"] == pytest.approx(fsum(values) / len(values))
            assert (observed["minimum"], observed["maximum"]) == (min(values), max(values))
        assert metric["change"] == metric["selected"] - metric["reference"]
        assert metric["residual"] == pytest.approx(0, abs=1e-12)
        assert metric["unit"] == saved["units"][k]


def test_hold_unchanged_options_and_keep_choice_locks_separate_from_explanations():
    saved = study()
    ref = next(r for r in saved["candidates"] if r["choices"] == {"x0": "B", "x1": "A", "x2": "A"})
    result = compare(saved, ref["id"], fixed={"x2": "B"})
    effects = result["effects"]
    assert effects["required_count"] == effects["observed_count"] == 4
    assert effects["eligible_count"] == 2 and result["feasible_count"] == 4
    assert effects["status"] == "complete" and [v["variable"] for v in effects["variables"]] == ["x1", "x2"]
    assert compare(saved, saved["selected_id"])["effects"]["status"] == "unchanged"
    ceiling = dict(metric="energy", value=0, op="<=", unit="kWh", source="illustrative")
    empty = compare(saved, limits=[ceiling])
    assert empty["selection"] is None and empty["effects"]["status"] == "no_selection"
    for missing in ["C00009", "x", ["C00001"]]:
        with pytest.raises(ValueError, match="evaluated candidate"):
            compare(saved, missing)


def test_no_allocation_when_an_original_check_or_required_screen_failed():
    saved = study(reject=["x0"])
    for data, blocked in [(saved, {}), (study(), {"C00002": ["Survey hold"]})]:
        rec = compare(data, blocked=blocked)["effects"]
        assert rec["status"] == "failed_checks" and rec["metrics"] == {}
        assert rec["excluded_count"] == 1 and rec["required_count"] == 8 and rec["first_exclusion"]
    rejected_ref = compare(study(reject=[]))["effects"]
    assert rejected_ref["status"] == "failed_checks" and rejected_ref["first_exclusion"] == "C00001"


def test_huge_missing_product_is_never_materialized():
    rows = [dict(id=f"C{i:05d}", choices={str(k): option for k in range(128)}, feasible=True)
            for i, option in enumerate(["a", "b", "unrelated"], 1)]
    rec = explain(dict(candidates=rows), "C00001", "C00002", set(), {"C00001", "C00002", "C00003"})
    assert rec["status"] == "incomplete_observations" and not rec["metrics"]
    assert rec["observed_count"] == 2 and rec["required_count"] == 2**128


def test_comparison_from_cli_and_mcp_including_an_independent_second_decision(tmp_path, monkeypatch):
    pytest.importorskip("mcp")
    from bsa.mcp_server import create_server

    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    root = tmp_path / "study"
    root.mkdir()
    saved = study()
    dump_json(root / "search.json", saved)
    dump_json(root / "manifest.json", dict(inputs={}, artifacts={"search.json": file_hash(root / "search.json")}))
    dump_json(tmp_path / "second.json", dict(schema="bsa.decision/1", source="test",
              objectives=saved["policy"]["objectives"], fixed_choices=dict(x0="A"), additional_constraints=[]))
    before = {f: f.read_bytes() for f in root.iterdir()}
    args = [sys.executable, "-B", "-m", "bsa.cli", "reselect", "study", "--compare-to", "C00001",
            "--also", "second.json"]
    response = subprocess.run(args, cwd=tmp_path, check=True, capture_output=True)
    report = json.loads(response.stdout)
    assert report["effects"]["required_count"] == 8
    assert report["comparisons"][0]["effects"]["required_count"] == 4

    async def check():
        _, result = await create_server().call_tool("bsa_reselect_design", dict(
            run_dir="study", compare_to="C00001", also=["second.json"]))
        assert result == report

    asyncio.run(check())
    assert before == {f: f.read_bytes() for f in root.iterdir()}
