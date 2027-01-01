"""An exact thermal equivalence class may share observations, never eligibility."""

from copy import deepcopy
import json
from math import prod
import os
from pathlib import Path
import runpy

import pytest

from bsa import workspace
from bsa import design_search_workflow as study
from bsa.optimization import decision
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

DATA = workspace.ROOT / "examples/optimization"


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
