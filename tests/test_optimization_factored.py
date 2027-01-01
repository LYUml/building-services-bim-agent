"""An exact thermal equivalence class may share observations, never eligibility."""

from copy import deepcopy
import json
from math import prod
import os
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest

from bsa import workspace
from bsa import design_search_workflow as study
from bsa.optimization import decision, solve
from bsa.optimization.receipts import _manifest
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

DATA = workspace.ROOT / "examples/optimization"


def test_reselection_checks_shared_jobs_even_with_a_direct_copy(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    root = tmp_path / "trial"
    uid, other = "C00001", "C00002"
    domain = SimpleNamespace(variables={"duct.x": ["small", "large", "third", "fourth"]},
                             baseline={"duct.x": "small"},
                             units={"fan_pressure_pa": "Pa", "electricity_kwh": "kWh"})
    policy = dict(source="Synthetic tied observations", search=dict(method="factored", max_evaluations=4),
                  objectives=dict(electricity_kwh=dict(sense="min", scale=1, weight=1, unit="kWh")),
                  constraints=[])

    def observe(_key, choices):
        pressure = 50 if choices["duct.x"] in ("small", "third") else 60
        return dict(metrics=dict(fan_pressure_pa=pressure, electricity_kwh=1), failures=[], details={})

    ledger = dict(solve(policy, domain, observe), policy=policy, inputs={},
                  evaluator="coupled", schema="bsa.optimization-result/1")
    (root / uid / "annual").mkdir(parents=True)
    dump_json(root / "search.json", ledger)
    dump_json(root / uid / "pressure.json", dict(metrics=dict(fan_pressure_pa=50), failures=[]))
    dump_json(root / uid / "annual/result.json", dict(metrics=dict(electricity_kwh=1), failures=[]))
    (root / uid / "model.ifc").touch()
    (root / uid / "annual/hourly.csv").touch()
    ids = [row["id"] for row in ledger["candidates"]]
    mapping = dict(schema="bsa.factored/1",
                   annual={uid: dict(air=uid, controls={}, rise_pa=50),
                           other: dict(air=other, controls={}, rise_pa=60)},
                   assignments={key: dict(air=key, annual=ids[i % 2]) for i, key in enumerate(ids)})

    def reseal(data):
        (root / "factorization.json").write_text(json.dumps(data), encoding="utf8")
        receipt = dict(inputs={}, artifacts=_manifest(root))
        (root / "manifest.json").write_text(json.dumps(receipt), encoding="utf8")

    reseal(mapping)
    for budget in (1, 2):
        result = decision.reselect(root, benchmark_budget=budget)
        assert result["benchmark"]["trial_ids"] == [uid, other][:budget]
        assert result["pareto_ids"] == ids
    # Swap two non-representatives outside the sample. Both job IDs still
    # exist, and neither the first use nor the direct winner has changed.
    swapped = deepcopy(mapping)
    swapped["assignments"][ids[2]]["annual"] = other
    swapped["assignments"][ids[3]]["annual"] = uid
    reseal(swapped)
    with pytest.raises(ValueError, match="pressure"):
        decision.reselect(root, benchmark_budget=1)
    altered = deepcopy(mapping)
    altered["annual"][other]["air"] = ids[3]
    reseal(altered)
    with pytest.raises(ValueError, match="representative"):
        decision.reselect(root, benchmark_budget=1)
    altered = deepcopy(mapping)
    altered["assignments"][ids[2]]["air"] = uid
    reseal(altered)
    with pytest.raises(ValueError, match="air design"):
        decision.reselect(root, benchmark_budget=1)
    for key in (uid, other):
        altered = deepcopy(mapping)
        altered["assignments"][key]["annual"] = "C99999"
        reseal(altered)
        with pytest.raises(ValueError, match="shared evidence"):
            decision.reselect(root, benchmark_budget=1)
    for field in ("id", "choices"):
        altered = deepcopy(ledger)
        altered["candidates"][1][field] = altered["candidates"][0][field]
        (root / "search.json").write_text(json.dumps(altered), encoding="utf8")
        reseal(mapping)
        with pytest.raises(ValueError, match="search order"):
            decision.reselect(root, benchmark_budget=1)


@pytest.mark.parametrize("pressures", [(150, 150), (100, 150, 150)])
def test_same_pressure_control_projection_outside_sample(tmp_path, monkeypatch, pressures):
    from bsa.annual_evaluator.options import prepare, project_for
    from bsa.optimization.factored import _plan

    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    config = load_json(DATA / "annual-config.json")
    config["options"]["heating"]["alias"] = config["options"]["heating"]["base"]
    project, _ = prepare(config, None)
    layouts = list("ABC"[:len(pressures)])
    air = {"duct.x": layouts}
    variables = dict(air, heating=["base", "setback", "alias"], cooling=["base"], lighting=["base"])
    baseline = {k: v[0] for k, v in variables.items()}
    domain = SimpleNamespace(variables=variables, baseline=baseline,
                             units={"fan_pressure_pa": "Pa", "electricity_kwh": "kWh"})
    policy = dict(source="Synthetic tied observations", search=dict(method="factored", max_evaluations=9),
                  objectives=dict(electricity_kwh=dict(sense="min", scale=1, weight=1, unit="kWh")),
                  constraints=[])

    def observe(_key, choices):
        pressure = pressures[layouts.index(choices["duct.x"])]
        return dict(metrics=dict(fan_pressure_pa=pressure, electricity_kwh=1), failures=[], details={})

    def bind(rise, path):
        # Synthetic model identities, real control resolution and request grouping.
        digest = file_hash(path)
        building = deepcopy(project)
        building["building"]["operation"]["ventilation"]["fan_pressure_rise_pa"] = rise
        for space in building["building"]["spaces"]:
            space["source"] += " SHA256 " + digest
        return building, dict(source_sha256=digest, ifc_sha256=digest, complete_space_coverage=True)

    root = tmp_path / "trial"
    designs, values = {}, {}
    for i, layout in enumerate(layouts, 1):
        uid = f"C{i:05d}"
        designs[(("duct.x", layout),)] = uid
        values[uid] = dict(metrics=dict(fan_pressure_pa=pressures[i - 1]))
        folder = root / "air" / uid
        folder.mkdir(parents=True)
        (folder / "model.ifc").write_text(layout)
    joint = SimpleNamespace(**vars(domain), air=SimpleNamespace(variables=air), config=config,
                            services=SimpleNamespace(prepare=bind, project_for=project_for),
                            thermal_config=lambda path, rise: rise)
    jobs, pairs = _plan(joint, root, designs, values, dict(energyplus="engine", epw="weather"))
    assert len(jobs) == 2 * len(set(pressures))
    ledger = dict(solve(policy, domain, observe), policy=policy, inputs={},
                  evaluator="coupled", schema="bsa.optimization-result/1")
    dump_json(root / "search.json", ledger)
    direct = root / "C00001"
    (direct / "annual").mkdir(parents=True)
    dump_json(direct / "pressure.json", dict(metrics=dict(fan_pressure_pa=pressures[0]), failures=[]))
    dump_json(direct / "annual/result.json", dict(metrics=dict(electricity_kwh=1), failures=[]))
    (direct / "model.ifc").touch()
    (direct / "annual/hourly.csv").touch()

    def reselect():
        mapping = dict(schema="bsa.factored/1", annual=jobs, assignments=pairs)
        (root / "factorization.json").write_text(json.dumps(mapping), encoding="utf8")
        receipt = dict(inputs={}, artifacts=_manifest(root))
        (root / "manifest.json").write_text(json.dumps(receipt), encoding="utf8")
        return decision.reselect(root, benchmark_budget=1)

    first, second, alias = list(pairs.values())[-3:]
    assert first["annual"] == alias["annual"] != second["annual"]
    assert jobs[first["annual"]]["air"] == f"C{len(layouts) - 1:05d}"
    assert reselect()["benchmark"]["trial_ids"] == ["C00001"]
    first["annual"], second["annual"] = second["annual"], first["annual"]
    with pytest.raises(ValueError, match="control projection"):
        reselect()


def test_branch_catalogue_uses_only_the_original_bores():
    original = load_json(DATA / "coupled.json")
    split = load_json(DATA / "branches.json")
    for key in ("objectives", "constraints"):
        assert split["policy"][key] == original["policy"][key]
    for key in original["air"].keys() - {"sizes"}:
        assert split["air"][key] == original["air"][key]
    schedules = original["air"]["sizes"]["supply"]
    assert set(split["air"]["sizes"]) == set(split["air"]["segments"])
    for uid, branch in split["air"]["sizes"].items():
        assert [item[uid] for item in branch["options"].values()] == [
            sizes[uid] for sizes in schedules["options"].values()]
        assert branch["options"][branch["baseline"]][uid] == schedules["options"][schedules["baseline"]][uid]
    product = prod(len(group["options"]) for group in split["air"]["sizes"].values())
    assert product == 1024 and split["policy"]["search"]["max_evaluations"] == product * 12


def test_equivalence_checks_full_resolved_project_and_geometry():
    from bsa.optimization.factored import thermal_key

    def request(digit):
        source = digit * 64
        label = "survey room A SHA256 " + source
        project = dict(building=dict(spaces=[dict(source=label, size_m=[4, 5, 3])],
                                     ventilation=dict(rise=120), lighting=10, heating=22))
        geometry = dict(ifc_sha256=source, source_sha256=source, complete_space_coverage=True,
                        north_axis_deg=0, guid="A")
        return [project, geometry, [20, 25], "engine", "weather"]

    a = request("a")
    before = deepcopy(a)
    baseline = thermal_key(*a)
    assert a == before and baseline == thermal_key(*request("b"))
    for field, value in [("ventilation", dict(rise=120.00000000001)), ("lighting", 11), ("heating", 21)]:
        other = request("b")
        other[0]["building"][field] = value
        assert baseline != thermal_key(*other)
    for field, value in [("guid", "B"), ("north_axis_deg", .001)]:
        other = request("b")
        other[1][field] = value
        assert baseline != thermal_key(*other)
    for index, value in [(2, [20, 26]), (3, "other engine"), (4, "other weather")]:
        other = request("b")
        other[index] = value
        assert baseline != thermal_key(*other)
    other = request("a")
    other[0]["building"]["spaces"][0]["source"] = "not the measured IFC"
    with pytest.raises(ValueError, match="provenance"):
        thermal_key(*other)
    with pytest.raises(ValueError, match="identity"):
        thermal_key(a[0], dict(a[1], ifc_sha256="b" * 64), *a[2:])


def test_factored_search_needs_coupled_inputs(tmp_path, monkeypatch):
    pytest.importorskip("ifcopenshell")
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    spec = load_json(DATA / "air.json")
    spec["policy"]["search"]["method"] = "factored"
    dump_json(tmp_path / "input.json", spec)
    with pytest.raises(ValueError, match="coupled evaluator"):
        study.run(tmp_path / "input.json", tmp_path / "run", model=DATA.parent / "model-readback/model.json")
    assert not (tmp_path / "run").exists()


def test_direct_vs_shared_native(tmp_path, monkeypatch):
    engine = os.environ.get("BSA_TEST_ENERGYPLUS")
    if not engine:
        pytest.skip("Set BSA_TEST_ENERGYPLUS for the shared annual regression")
    pytest.importorskip("ifcopenshell")
    pytest.importorskip("fluids")
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    spec = load_json(DATA / "branches.json")
    for name, group in spec["air"]["sizes"].items():
        allowed = {group["baseline"]}
        if name == "west":
            allowed.add("D125")
        group["options"] = {k: v for k, v in group["options"].items() if k in allowed}
    config = load_json(DATA / "annual-config.json")
    config["options"] = {k: {"base": v["base"]} for k, v in config["options"].items()}
    dump_json(tmp_path / "config.json", config)
    opts = dict(model=DATA / "supply.json", annual=tmp_path / "config.json", energyplus=Path(engine),
                epw=next((DATA.parent / "annual-energy").glob("*.epw.gz")))
    for name in ("exact", "factored"):
        spec["policy"]["search"] = dict(method=name, max_evaluations=2)
        dump_json(tmp_path / (name + ".json"), spec)
        study.run(tmp_path / (name + ".json"), tmp_path / name, **opts, workers=2)
    direct = load_json(tmp_path / "exact/search.json")
    root = tmp_path / "factored"
    full = load_json(root / "search.json")
    assert direct["candidates"] == full["candidates"]
    assert direct["selected_id"] == full["selected_id"] == "C00002"
    assert full["selected_minus_baseline"]["electricity_kwh"] == 0
    assert full["selected_minus_baseline"]["duct_surface_m2"] < 0
    problem = tmp_path / "factored.json"
    result = study.verify(problem, root, **opts)
    assert result["recalculated_count"] == 2
    assert result["factorization"] == dict(annual_requests=1, joint_trials=2, air_designs=2,
                                           air_passing=2, optical_layouts=0)
    answer = decision.reselect(root)
    assert answer["selected_id"] == result["selected_id"]
    assert answer["selection_evidence"]["paths"]["model"] == "C00002/model.ifc"
    from bsa.optimization.factored import evidence

    links = evidence(root, dict(full, selected_id="C00001"), answer["selection"])
    assert links["shared"] and links["paths"]["model"] == "air/C00002/model.ifc"
    assert links["paths"]["annual"] == "annual/C00001/result.json"
    checker = runpy.run_path(str(workspace.ROOT / "benchmarks/optimization/check.py"))
    assert checker["check"](root, problem)["selected"] == "C00002"
    # Repairing the file list after changing the shared result binding must not pass replay.
    folder = root / "factorization.json"
    mapping = load_json(folder)
    mapping["assignments"]["C00002"]["air"] = "C00001"
    folder.write_text(json.dumps(mapping), encoding="utf8")
    manifest = load_json(root / "manifest.json")
    manifest["artifacts"][folder.name] = file_hash(folder)
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf8")
    with pytest.raises(ValueError, match="air design"):
        decision.reselect(root)
    with pytest.raises(ValueError, match="factorization"):
        study.verify(problem, root, **opts)
