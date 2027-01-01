"""Exercise equipment choices on small measured plans with explicitly synthetic electricity."""

import asyncio
from copy import deepcopy
import csv
import json
import runpy
from types import SimpleNamespace

import pytest

from bsa import workspace
from bsa.optimization import decision, equipment, solve, study
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

EXAMPLES = workspace.ROOT / "examples/optimization"


def _run(root, model, ac026):
    from bsa.roomair.optimization import choices, planning

    root.mkdir()
    config = load_json(EXAMPLES / ("roomair-low-static.json" if ac026 else "roomair-config.json"))
    config.pop("heating_groups", None)
    options = config["options"]
    options["heating"].pop("reference", None)
    options["equipment"].pop("reserve", None)
    options["cooling"].pop("relaxed", None)
    domain = SimpleNamespace(variables={k: list(v) for k, v in options.items()}, baseline=config["baseline"],
                             units={"electricity_kwh": "kWh", "min_spare_pa": "Pa", "awake_discomfort_h": "h",
                                    "min_comfort_fraction": "1", "min_sensitivity_fraction": "1"})
    native = dict(model=file_hash(model), epw="same", engine="test", expand="same", idd="same")
    inputs = dict(model=file_hash(model), epw="same", energyplus="test", annual=choices.canonical_hash(config))
    policy = dict(source="Synthetic cost on measured plans", search=dict(method="exact", max_evaluations=2),
                  objectives={"electricity_kwh": dict(sense="min", unit="kWh", scale=1, weight=1)}, constraints=[])

    def observe(uid, selection):
        brief, rank = choices.resolve(config, selection)
        _, plan = planning.plan(load_json(model), brief, rank)
        path = root / uid
        path.mkdir()
        dump_json(path / "source.json", dict(schema="bsa.roomair-inputs/1", configuration=config,
                                            choices=selection, inputs=native))
        dump_json(path / "plan.json", plan)
        hours = len(brief["simulation"]["awake_hours"]) * 365

        def complete(speed):
            return dict(vr_ms=speed, hours=hours, inside_hours=hours, fraction=1, unavailable_hours=0)

        zones = {r["key"]: dict(comfort=complete(.1), sensitivity=complete(.2)) for r in plan["rooms"]}
        dump_json(path / "annual.json", dict(base=dict(hours=8760, zones=zones)))
        with (path / "zones.csv").open("w", encoding="utf8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["zone", "room_id", "indoor", "outdoor", "height_m", "awake_h", "comfort_fraction",
                             "sensitivity_fraction", "comfort_unavailable_h", "outside_or_unavailable_h"])
            for r in plan["rooms"]:
                writer.writerow([r["key"], r["room"], r["indoor"], r["outdoor"], 2.6, hours, 1, 1, 0, 0])
        metrics = dict(electricity_kwh=(7 if ac026 else 4) + int(selection["heating"] == "warm"),
                       awake_discomfort_h=0, min_comfort_fraction=1, min_sensitivity_fraction=1,
                       min_spare_pa=min(r["spare_pa"] for r in plan["rooms"]))
        return dict(metrics=metrics, failures=["unmet"] if selection["heating"] == "base" else [], details={})

    result = dict(solve(policy, domain, observe), policy=policy, evaluator="roomair",
                  inputs=inputs, schema="bsa.optimization-result/1")
    dump_json(root / "search.json", result)
    dump_json(root / "manifest.json", dict(inputs=inputs, artifacts=study._manifest(root)))


@pytest.fixture(scope="module")
def equipment_files(tmp_path_factory):
    """Build both families once. Only immutable file contents cross test boundaries."""
    pytest.importorskip("shapely")
    tmp_path = tmp_path_factory.mktemp("equipment")
    model = tmp_path / "survey.json"
    data = load_json(EXAMPLES / "dwelling.json")
    for row in data["elements"]:
        if row["category"] == "area":
            row["h"] = 2.6
    dump_json(model, data)
    for family in ["first", "second"]:
        _run(tmp_path / family, model, family == "second")
    return tuple((p.relative_to(tmp_path), p.read_bytes()) for p in tmp_path.rglob("*") if p.is_file())


@pytest.fixture
def pair(tmp_path, monkeypatch, equipment_files):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    for name, content in equipment_files:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return tmp_path / "first", tmp_path / "second", tmp_path / "survey.json"


def test_compare_both_families_and_preserve_each_original_exclusion(pair):
    a, b, survey = pair
    kw = dict(indoor_height_model=survey, alternative_roomair=b)
    result = decision.reselect(a, **kw, benchmark_budget=4)
    assert result["evaluated_count"] == 4 and result["search_complete"]
    assert result["original_feasible_count"] == 2 and result["feasible_count"] == 1
    assert result["selection"]["metrics"]["electricity_kwh"] == 8
    assert result["eligible_by_option"]["system"] == {"FDXM": 0, "AC026": 1}
    assert result["benchmark"]["selected_id"] == result["selected_id"]
    info = result["equipment_comparison"]
    assert info["before_mounting"]["system"] == "FDXM"
    assert info["selection"] == dict(system="AC026", study="alternative", candidate_id="C00002")
    assert info["front"] == {result["selected_id"]: info["selection"]}
    assert not info["field_verified"] and not info["construction_approved"] and not info["installation_verified"]
    guard = info["sources"]["AC026"]["mounting"]
    assert guard["status"] == "review" and guard["shortest_run_mm"] >= 300
    assert guard["circuits"]["Z001"]["centred_base_mm"] == 2280.5
    assert decision.reselect(b, indoor_height_model=survey)["indoor_height"] == guard
    assert decision.reselect(a)["feasible_count"] == decision.reselect(b)["feasible_count"] == 1
    reverse = decision.reselect(b, alternative_roomair=a, indoor_height_model=survey)
    assert reverse["equipment_comparison"]["selection"]["study"] == "primary"
    assert reverse["selection"]["choices"] == result["selection"]["choices"]
    assert reverse["ledger_sha256"] != result["ledger_sha256"]
    pref = survey.parent / "preference.json"
    base = result["decision"]
    dump_json(pref, dict(base, fixed_choices={"system": "FDXM"}))
    assert decision.reselect(a, pref, **kw)["selection"] is None
    with pytest.raises(ValueError, match="different optimization ledger"):
        decision.reselect(b, pref, alternative_roomair=a, indoor_height_model=survey)
    pref.write_text(json.dumps(dict(base, additional_constraints=[
        dict(op=">=", metric="min_spare_pa", unit="Pa", value=5, source="Illustrative reserve")])))
    none = decision.reselect(a, pref, **kw)
    assert none["equipment_comparison"]["selection"] is None and none["feasible_count"] == 0


def test_reject_unmatched_inputs_and_rebuilt_guard_disagreements(pair):
    a, b, survey = pair
    with pytest.raises(ValueError, match="original survey"):
        decision.reselect(a, alternative_roomair=b)
    with pytest.raises(ValueError, match="different supported"):
        decision.reselect(a, alternative_roomair=a, indoor_height_model=survey)
    x, y = [(root, load_json(root / "search.json"), file_hash(root / "search.json")) for root in (a, b)]
    bad = deepcopy(y)
    bad[1]["policy"]["objectives"]["electricity_kwh"]["scale"] = 5
    with pytest.raises(ValueError, match="same survey"):
        equipment.combine((x, bad), survey)
    with pytest.raises(ValueError, match="complete roomair"):
        equipment.combine((x, (b, dict(y[1], search_complete=False), y[2])), survey)
    path = b / "C00002/plan.json"
    plan = load_json(path)
    plan["rooms"][0]["product_screen"]["mounting"]["length_mm"]["return_air"] = 295
    path.write_text(json.dumps(plan))
    receipt = dict(inputs=y[1]["inputs"], artifacts=study._manifest(b))
    (b / "manifest.json").write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="product evidence"):
        decision.reselect(a, alternative_roomair=b, indoor_height_model=survey)


def test_room_comparison_resolves_joint_ids_and_keeps_height_exclusions(pair):
    a, b, survey = pair
    kwargs = dict(alternative_roomair=b, indoor_height_model=survey)
    result = decision.reselect(a, **kwargs)
    reference = result["selection"]["choices"]
    rule = dict(reference=reference, checks=["primary", "sensitivity"])
    pref = survey.parent / "comfort.json"
    dump_json(pref, dict(result["decision"], room_comfort=rule))
    decision_result = decision.reselect(a, pref, **kwargs)
    info = decision_result["equipment_comparison"]
    assert info["comfort_reference"] == info["selection"] == result["equipment_comparison"]["selection"]
    assert decision_result["room_comfort"]["compared_count"] == 1
    assert decision_result["room_comfort"]["reference_id"] == result["selected_id"]
    assert decision_result["room_comfort"]["selection_minus_reference"]["electricity_kwh"] == 0
    rule["reference"] = dict(reference, system="FDXM")
    pref.write_text(json.dumps(dict(result["decision"], room_comfort=rule)))
    with pytest.raises(ValueError, match="passing"):
        decision.reselect(a, pref, **kwargs)


def test_read_only_worker_returns_candidate_in_its_original_study(pair):
    pytest.importorskip("mcp")
    from bsa.mcp_server import create_server

    a, b, survey = pair
    expected = decision.reselect(a, alternative_roomair=b, indoor_height_model=survey)

    async def run():
        server = create_server()
        request = dict(run_dir=a.name, alternative_roomair=b.name, indoor_height_model=survey.name)
        _, response = await server.call_tool("bsa_reselect_design", request)
        assert response == expected
        with pytest.raises(Exception, match="escapes selected project"):
            await server.call_tool("bsa_reselect_design", dict(request, alternative_roomair="../unauthorized"))

    asyncio.run(run())


def test_independent_clear_run_and_pressure_audit(pair):
    _, b, _ = pair
    check = runpy.run_path(str(workspace.ROOT / "benchmarks/optimization/check.py"))["ac026"]
    row = load_json(b / "C00001/plan.json")["rooms"][0]
    brief = load_json(b / "C00001/source.json")["configuration"]["brief"]
    zone = dict(zone=row["key"], room_id=row["room"], indoor=row["indoor"], outdoor=row["outdoor"],
                height_m=2.6, supply_l_s=133, external_pa=row["external_pa"], spare_pa=row["spare_pa"],
                duct_m=row["duct_m"])
    assert check(brief, row, zone) == []
    with pytest.raises(ValueError, match="available pressure"):
        check(brief, row, dict(zone, spare_pa=5))
    row["product_screen"]["mounting"]["length_mm"]["return_air"] = 290
    with pytest.raises(ValueError, match="clear length"):
        check(brief, row, zone)
