"""Preserve comfort in each room when redistributing heat among rooms."""

import csv
import json
from types import SimpleNamespace

import pytest

from bsa.optimization import decision, room_limits, solve, study
from bsa.readback.codec import dump_json, load_json


@pytest.fixture
def example(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    root = tmp_path / "trial"
    root.mkdir()
    # One awake hour per day. Each count includes one unavailable hour.
    cases = {"A": (10, (10, 20), (15, 15)), "B": (7, (20, 10), (12, 13)),
             "C": (8, (10, 19), (14, 16)), "D": (4, (5, 5), (4, 4))}
    units = dict(electricity_kwh="kWh", awake_discomfort_h="h",
                 min_comfort_fraction="1", min_sensitivity_fraction="1")
    domain = SimpleNamespace(variables={"heating": list(cases)}, baseline={"heating": "A"}, units=units)
    goals = dict(electricity_kwh=dict(sense="min", unit="kWh", weight=1, scale=1))
    policy = dict(source="Example", search=dict(method="exact", max_evaluations=len(cases)),
                  objectives=goals, constraints=[])
    config = dict(brief=dict(simulation=dict(awake_hours=[9], vr_ms=0.1, sensitivity_ms=0.2, comfort_fraction=0.92)))
    ids = {"Z001": "North", "Z002": "South"}

    def measurement(h, speed):
        return dict(hours=365, vr_ms=speed, fraction=(365 - h) / 365, inside_hours=365 - h, unavailable_hours=1)

    def observe(uid, choices):
        index = choices["heating"]
        kwh, primary, alternate = cases[index]
        path = root / uid
        path.mkdir()
        dump_json(path / "source.json", dict(schema="bsa.roomair-inputs/1", configuration=config, inputs={},
                                            choices=choices, zone_ids=ids))
        dump_json(path / "plan.json", dict(rooms=[dict(key=k, room=v) for k, v in ids.items()]))
        zones = {}
        with (path / "zones.csv").open("w", encoding="utf8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["zone", "room_id", "awake_h", "comfort_fraction", "sensitivity_fraction",
                             "comfort_unavailable_h", "outside_or_unavailable_h"])
            for key, h, alt in zip(ids, primary, alternate, strict=True):
                zones[key] = dict(comfort=measurement(h, 0.1), sensitivity=measurement(alt, 0.2))
                writer.writerow([key, ids[key], 365, (365 - h) / 365, (365 - alt) / 365, 1, h])
        dump_json(path / "annual.json", dict(base=dict(hours=8760, zones=zones)))
        metrics = dict(electricity_kwh=kwh, awake_discomfort_h=sum(primary),
                       min_comfort_fraction=(365 - max(primary)) / 365,
                       min_sensitivity_fraction=(365 - max(alternate)) / 365)
        return dict(metrics=metrics, failures=["capacity"] if index == "D" else [], details={})

    saved = dict(solve(policy, domain, observe), schema="bsa.optimization-result/1", policy=policy,
                 evaluator="roomair", inputs={})
    dump_json(root / "search.json", saved)
    dump_json(root / "manifest.json", dict(inputs={}, artifacts=study._manifest(root)))
    prefs = dict(schema="bsa.decision/1", source="Example", objectives=goals, additional_constraints=[],
                 room_comfort=dict(reference=domain.baseline, checks=["primary"]))
    return root, tmp_path / "preference.json", prefs


@pytest.mark.parametrize("checks,uid,count", [
    (["primary"], "C00003", 2), (["sensitivity"], "C00002", 2), (["primary", "sensitivity"], "C00001", 1)
])
def test_per_room_exclusions_survive_reranking_and_budget_benchmark(example, checks, uid, count):
    root, path, prefs = example
    assert decision.reselect(root)["selected_id"] == "C00002"
    prefs["room_comfort"]["checks"] = checks
    path.write_text(json.dumps(prefs))
    result = decision.reselect(root, path, benchmark_budget=4)
    report = result["room_comfort"]
    assert result["decision"] == prefs and report["reference_id"] == "C00001"
    assert result["selected_id"] == result["benchmark"]["selected_id"] == uid
    assert result["feasible_count"] == report["remaining_count"] == count
    assert report["excluded_count"] == 3 - count and report["compared_count"] == 3
    assert report["worse_counts"]["Z001"] == {"primary": 1, "sensitivity": 0}
    change = report["selection_minus_reference"]
    if uid == "C00003":
        assert change["electricity_kwh"] == -2 and change["awake_discomfort_h"] == -1
        assert change["outside_or_unavailable_h"]["Z002"] == dict(primary=-1, sensitivity=1)
    if uid == "C00002":
        assert change["awake_discomfort_h"] == 0
        assert change["outside_or_unavailable_h"]["Z001"]["primary"] == 10
    if "primary" in checks:
        path.write_text(json.dumps(dict(prefs, fixed_choices={"heating": "B"})))
        result = decision.reselect(root, path)
        assert not result["selection"] and result["room_comfort"]["selection_minus_reference"] is None
        reason = "Z001 primary outside or unavailable hours exceed reference"
        assert result["additional_exclusion_counts"][reason] == 1


def test_explicit_evaluated_reference_and_recognized_speeds_required(example):
    root, path, prefs = example
    rule = prefs["room_comfort"]
    invalid_checks = [[], ["primary", "primary"], ["bad"], "primary", [{}]]
    bad_rules = [None, {}, dict(rule, extra=1), dict(rule, reference={}),
                 dict(rule, reference={"heating": "D"}), dict(rule, reference={"heating": "E"})]
    for bad in bad_rules + [dict(rule, checks=c) for c in invalid_checks]:
        path.write_text(json.dumps(dict(prefs, room_comfort=bad)))
        with pytest.raises(ValueError):
            decision.reselect(root, path)
    with pytest.raises(ValueError, match="roomair"):
        room_limits.protect({"evaluator": "air"}, rule, None, {})
    with pytest.raises(ValueError, match="passing"):
        room_limits.protect(load_json(root / "search.json"), rule, None, {"C00001": ["height"]})


def test_compare_multiple_policies_reuses_evidence_without_sharing_exclusions(example, monkeypatch):
    root, path, prefs = example
    both = path.parent / "both.json"
    empty = path.parent / "locked.json"
    dump_json(path, prefs)
    strict = dict(prefs, room_comfort=dict(prefs["room_comfort"], checks=["primary", "sensitivity"]))
    dump_json(both, strict)
    dump_json(empty, dict(strict, fixed_choices={"heating": "B"}))
    options = [None, both, empty, path]
    expected = [decision.reselect(root, p, benchmark_budget=4) for p in options]
    assert [r["selected_id"] for r in expected] == ["C00002", "C00001", None, "C00003"]
    scanned, inspected = [], []
    inventory, rooms = decision._manifest, room_limits.read_rooms

    def record_inventory(directory):
        scanned.append(directory)
        return inventory(directory)

    def record_zone(folder, row):
        inspected.append(row["id"])
        return rooms(folder, row)

    monkeypatch.setattr(decision, "_manifest", record_inventory)
    monkeypatch.setattr(room_limits, "read_rooms", record_zone)
    result = decision.reselect(root, also=options[1:], benchmark_budget=4)
    comparisons = result.pop("comparisons")
    assert [result, *comparisons] == expected
    assert scanned == [root.resolve()] and sorted(inspected) == ["C00001", "C00002", "C00003"]
    for invalid in ([], "path", [None], {}):
        with pytest.raises(ValueError, match="nonempty list"):
            decision.reselect(root, also=invalid)
    with pytest.raises(ValueError, match="permitted workspace"):
        decision.reselect(root, also=[root.parent / "missing.json"])
    path.write_text(json.dumps(dict(prefs, ledger_sha256="wrong")))
    with pytest.raises(ValueError, match="different optimization ledger"):
        decision.reselect(root, also=[both, path])


def test_only_requested_hourly_metrics_use_sql_and_share_observations(example, monkeypatch):
    from bsa import workspace
    from bsa.optimization import hourly_speed

    root, _, _ = example
    calls = []

    def trace(folder, basis):
        calls.append(folder.name)
        assert basis["awake_h"] == 365
        for k, record in load_json(folder / "annual.json")["base"]["zones"].items():
            def series(speed):
                passed = record[speed]["inside_hours"]
                return "P" * passed + "C" * (364 - passed) + "?"
            yield k, series("comfort"), series("sensitivity")[::-1]

    monkeypatch.setattr(hourly_speed, "states", trace)
    base = workspace.ROOT / "examples/optimization"
    files = [base / f"dwelling-hourly-{k}.json" for k in ["maximin", "protection", "allowance", "comfort", "gains", "cost"]]
    strict = load_json(files[1])
    strict["additional_constraints"][-1].update(value=0.92, source="Illustrative fixture target")
    bound = root.parent / "strict.json"
    dump_json(bound, strict)
    view = decision.reselect(root, also=[*files, base / "dwelling-speed.json", bound], benchmark_budget=4)
    strongest, relaxed, reserve, comfort, gains, cost, annual, empty = view.pop("comparisons")
    assert gains["feasible_count"] == 3 and gains["selected_id"] == "C00002"
    assert cost["selected_id"] is None and cost["feasible_count"] == 0
    assert comfort["feasible_count"] == 3 and comfort["selected_id"] == "C00003"
    assert comfort["selection"]["metrics"]["awake_discomfort_h"] == 29
    assert relaxed["feasible_count"] == 3 and relaxed["selected_id"] == "C00002"
    assert calls == [f"C{i:05d}" for i in range(1, 5)]
    assert view == decision.reselect(root, benchmark_budget=4)
    assert "hourly_speed" not in annual and "min_hourly_speed_comfort_fraction" not in annual["units"]
    assert strongest["selected_id"] == "C00002" and strongest["original_feasible_count"] == 3
    assert strongest["selection"]["metrics"]["min_hourly_speed_comfort_fraction"] == 333 / 365
    assert strongest["selection"]["metrics"]["worst_hourly_speed_discomfort_h"] == 55
    assert strongest["hourly_speed"]["maximum_deficit_h_per_room"] == 29
    assert strongest["hourly_speed"]["selection"]["Z001"]["additional_at_sensitivity_h"] == 12
    assert empty["selected_id"] is empty["hourly_speed"]["selection"] is None
    assert empty["infeasibility"]["conflict"][0]["all_other_conditions"]["value"] == 333 / 365
    assert reserve["selected_id"] == "C00003" and reserve["selection"]["metrics"]["hourly_speed_allowance_h"] == 10
    assert reserve["benchmark"]["selected_id"] == "C00003"


def test_worst_speed_hours_match_all_static_room_scenarios():
    from itertools import product
    from random import Random
    from bsa.optimization.comfort_scenarios import totals

    rng = Random(713)
    for _ in range(32):
        rooms = {z: {"primary": rng.randrange(3286), "sensitivity": rng.randrange(3286)} for z in range(7)}
        measures = totals(rooms)
        names = ("primary", "sensitivity")
        losses = [sum(rooms[z][k] for z, k in enumerate(options)) for options in product(names, repeat=7)]
        assert measures["sensitivity_discomfort_h"] == losses[-1]
        assert measures["worst_common_speed_discomfort_h"] == max(losses[0], losses[-1])
        assert measures["worst_independent_speed_discomfort_h"] == max(losses)
        assert measures["worst_independent_speed_discomfort_h"] >= measures["worst_common_speed_discomfort_h"]


def test_speed_objectives_constraints_and_protection_share_an_immutable_source(example):
    from bsa import workspace

    root, path, prefs = example
    original = load_json(root / "search.json")
    template = load_json(workspace.ROOT / "examples/optimization/dwelling-speed.json")
    dump_json(path, template)
    common = path.parent / "common.json"
    bound = path.parent / "bound.json"
    k = "worst_independent_speed_discomfort_h"
    other = "worst_common_speed_discomfort_h"
    dump_json(common, json.loads(json.dumps(template).replace(k, other)))
    rule = dict(metric="sensitivity_discomfort_h", op="<=", value=26, source="Test", unit="h")
    dump_json(bound, dict(prefs, additional_constraints=[rule]))
    first = decision.reselect(root, also=[path, common, bound], benchmark_budget=4)
    independent, shared, empty = first.pop("comparisons")
    assert first == decision.reselect(root, benchmark_budget=4)
    assert "comfort_scenarios" not in first and k not in first["units"]
    assert independent["comfort_scenarios"]["speed_ms"] == {"primary": 0.1, "sensitivity": 0.2}
    assert independent["benchmark"]["selected_id"] == independent["selected_id"] == "C00002"
    assert shared["attainment"]["objectives"][other]["best_value"] == 30
    assert independent["attainment"]["objectives"][k]["best_value"] == 33
    assert independent["selected_minus_baseline"][k] == -2
    assert independent["units"][k] == "h"
    assert empty["selected_id"] is None and empty["room_comfort"]["remaining_count"] == 2
    assert load_json(root / "search.json") == original
    rule["unit"] = "kWh"
    bound.write_text(json.dumps(dict(prefs, additional_constraints=[rule])))
    with pytest.raises(ValueError, match="unit"):
        decision.reselect(root, bound)


def test_two_speed_gaps_use_the_same_eligible_designs_and_units(example):
    from bsa import workspace

    root, path, _ = example
    template = load_json(workspace.ROOT / "examples/optimization/dwelling-speed-regret.json")
    dump_json(path, template)
    study_result = decision.reselect(root, path)
    assert study_result["selected_id"] == "C00002"
    assert study_result["selection"]["score"] == 1
    assert study_result["regret"]["scaled_gaps"] == {"awake_discomfort_h": 1, "sensitivity_discomfort_h": 0}
    assert set(study_result["pareto_ids"]) == {"C00002", "C00003"}
    assert study_result["feasible_count"] == 3
    # Only B passes both the original screen and the tighter cap. Recompute both benchmarks.
    template["additional_constraints"][0]["value"] = 7
    capped = path.parent / "capped.json"
    dump_json(capped, template)
    narrowed = decision.reselect(root, capped)
    assert narrowed["feasible_count"] == 1 and narrowed["selection"]["score"] == 0
    assert narrowed["attainment"]["joint_best_ids"] == ["C00002"]
    # Higher relative priority on the primary-speed hours should recover C.
    template.pop("criterion")
    template["additional_constraints"][0]["value"] = 10
    template["objectives"]["awake_discomfort_h"]["weight"] = 6
    weighted = path.parent / "weighted.json"
    dump_json(weighted, template)
    assert decision.reselect(root, weighted)["selected_id"] == "C00003"


def test_changed_room_assignments_and_missing_hours_are_rejected(example):
    root, path, prefs = example
    path.write_text(json.dumps(prefs))
    folder = root / "C00003"
    schedule = folder / "zones.csv"
    original = schedule.read_text()

    def renew_receipt():
        receipt = dict(inputs={}, artifacts=study._manifest(root))
        (root / "manifest.json").write_text(json.dumps(receipt))

    for change in (original.replace("North", "South"), original.replace(",1,19", ",0,19"),
                   original.replace(",1,19", ",1,18"), original.replace(",365,", ",364,")):
        schedule.write_text(change)
        with pytest.raises(ValueError, match="artifacts"):
            decision.reselect(root, path)
        renew_receipt()
        with pytest.raises(ValueError, match="Changed room|Missing hours"):
            decision.reselect(root, path)
    schedule.write_text(original)
    raw = load_json(folder / "annual.json")
    raw["base"]["zones"]["Z002"]["sensitivity"]["inside_hours"] += 1
    (folder / "annual.json").write_text(json.dumps(raw))
    renew_receipt()
    with pytest.raises(ValueError, match="air speed or fraction"):
        decision.reselect(root, path)
