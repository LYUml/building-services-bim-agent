"""Exercise the scoped decision API through native IFC and an isolated MCP worker."""

import asyncio
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from zipfile import ZipFile

import pytest

from bsa import workspace
from bsa import design_search_workflow as study
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

DATA = workspace.ROOT / "examples" / "optimization"
MODEL = workspace.ROOT / "examples" / "model-readback" / "model.json"


@pytest.fixture
def project(tmp_path, monkeypatch):
    pytest.importorskip("fluids")
    pytest.importorskip("ifcopenshell")
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    shutil.copyfile(MODEL, tmp_path / "model.json")
    problem = load_json(DATA / "air.json")
    problem["policy"]["search"] = dict(method="adaptive", max_evaluations=6)
    dump_json(tmp_path / "problem.json", problem)
    return tmp_path


def test_direct_report_compatibility_is_exact_and_checked_before_solver_replay(project, monkeypatch):
    from bsa.optimization import report

    src, model, out = project / "problem.json", project / "model.json", project / "out"
    study.run(src, out, model=model)
    data = load_json(out / "search.json")
    raw = Path(report.__file__).with_name("report.html").read_text(encoding="utf8")
    legacy = raw.replace("<!--study-->", json.dumps(data, separators=(",", ":"), sort_keys=True)
                         .replace("<", r"\u003c")).encode("utf8")
    assert not report.matches(legacy, data, dict(assignments={"a": "b"}, counts={}))
    assert legacy != (out / "report.html").read_bytes()

    def issue(copy):
        page, receipt = out / "report.html", out / "manifest.json"
        page.write_bytes(copy)
        saved = load_json(receipt)
        saved["artifacts"]["report.html"] = file_hash(page)
        receipt.write_text(json.dumps(saved))

    issue(legacy)
    assert study.verify(src, out, model=model)["recalculated_count"] == 6
    assert (out / "report.html").read_bytes() == legacy
    monkeypatch.setattr("bsa.optimization.study.evaluation",
                        lambda *args, **kwargs: pytest.fail("Unexpected solver replay"))
    for altered in (legacy.replace(b"/* shared links */", b""), legacy + b" ", legacy.replace(b"C00001", b"C00005")):
        issue(altered)
        with pytest.raises(ValueError, match="Changed optimization report"):
            study.verify(src, out, model=model)


def test_round_trip_and_tamper(project):
    src, model, out = project / "problem.json", project / "model.json", project / "out"
    before = file_hash(model)
    result = study.run(src, out, model=model)
    assert result["evaluated_count"] == 6 and result["front_scope"] == "evaluated_candidates_only"
    assert result["selected_id"] and result["baseline_id"] == "C00001"
    assert not result["design_accepted"] and file_hash(model) == before
    checked = study.verify(src, out, model=model)
    assert checked["recalculated_count"] == 6
    selected = out / result["selected_id"]
    assert load_json(selected / "pressure.json")["details"]["ifc_sweeps_checked"] == 3
    with pytest.raises(ValueError, match="separate run"):
        study.run(src, project, model=model)
    with pytest.raises(FileExistsError):
        study.run(src, out, model=model)
    (out / "unknown.txt").write_text("extra")
    with pytest.raises(ValueError, match="artifacts"):
        study.verify(src, out, model=model)
    (out / "unknown.txt").unlink()
    # Repair the hash after a forged result. Full replay must still refuse it.
    path = selected / "pressure.json"
    data = load_json(path)
    data["metrics"]["fan_pressure_pa"] += 1
    path.write_text(json.dumps(data))
    receipt = out / "manifest.json"
    forged = load_json(receipt)
    forged["artifacts"][path.relative_to(out).as_posix()] = file_hash(path)
    receipt.write_text(json.dumps(forged))
    with pytest.raises(ValueError, match="recalculation"):
        study.verify(src, out, model=model)


def test_no_feasible_and_safe_report(project):
    spec = load_json(project / "problem.json")
    spec["policy"]["constraints"][0]["value"] = 999
    spec["policy"]["source"] = "</script><img src=x>"
    dump_json(project / "blocked.json", spec)
    result = study.run(project / "blocked.json", project / "rejected", model=MODEL)
    assert not result["selected_id"] and result["feasible_count"] == 0
    assert result["recalculated_count"] == 1
    assert "</script><img" not in (project / "rejected/report.html").read_text(encoding="utf8")


def test_wrong_source_diameter_and_missing_assumption(project):
    spec = load_json(project / "problem.json")
    spec["air"]["sizes"]["north"]["options"]["D200"]["north"] = 0.3
    dump_json(project / "case.json", spec)
    with pytest.raises(ValueError, match="Baseline diameter"):
        study.run(project / "case.json", project / "wrong", model=MODEL)
    assert not (project / "wrong").exists()
    spec["air"]["fan"]["source"] = " "
    dump_json(project / "empty.json", spec)
    with pytest.raises(ValueError, match="source"):
        study.run(project / "empty.json", project / "bad", model=MODEL)


def test_changed_flow_and_wrong_direction(project):
    model = load_json(MODEL)
    duct = next(e for e in model["elements"] if e["uid"] == "trunk")
    duct["flow_l_s"] += 10
    dump_json(project / "inconsistent.json", model)
    with pytest.raises(ValueError, match="duty|duties"):
        study.run(project / "problem.json", project / "wrong", model=project / "inconsistent.json")
    assert not (project / "wrong/manifest.json").exists()
    duct["ports"][1]["direction"] = "in"
    dump_json(project / "reversed.json", model)
    with pytest.raises(ValueError):
        study.run(project / "problem.json", project / "bad", model=project / "reversed.json")


def test_installed_sizes_survive_each_stress_case(project, monkeypatch):
    from bsa.optimization.air import Air

    spec = load_json(DATA / "robust.json")
    a = Air(spec["air"], MODEL, services=study.SupplyExchange())
    nominal = {"duct.trunk": "D200", "duct.south": "D125", "duct.north": "D160", "fan_control": "reset"}
    bad = a.evaluate(nominal, project / "nominal")
    assert bad["metrics"]["pressure_margin_pa"] >= 4
    assert bad["metrics"]["worst_pressure_margin_pa"] < 0
    assert any("derated" in reason for reason in bad["failures"])
    result = study.run(DATA / "robust.json", project / "robust", model=MODEL)
    assert result["evaluated_count"] == 72 and result["feasible_count"] == 14
    row = result["selection"]
    assert row["parent"] and row["choices"] != nominal
    assert row["metrics"]["worst_pressure_margin_pa"] >= 4
    assert row["metrics"]["worst_fan_bin_kwh"] > row["metrics"]["fan_bin_kwh"]
    pressure = load_json(project / "robust" / result["baseline_id"] / "pressure.json")
    for stress in pressure["details"]["stress"].values():
        assert stress["metrics"]["fan_pressure_pa"] == pressure["metrics"]["fan_pressure_pa"]

    # Restart at the selected native IFC with that installation as the reference.
    # Exact ordering changes, every physical alternative and its front membership must survive.
    model = project / "robust" / row["id"] / "model.ifc"
    for name, group in spec["air"]["sizes"].items():
        group["baseline"] = row["choices"]["duct." + name]
    spec["air"]["fan"]["baseline"] = row["choices"]["fan_control"]
    spec["policy"]["search"]["method"] = "exact"
    other = project / "restart"
    # Preserve the declared scenario order in the sequence of rejection messages.
    (project / "restart.json").write_text(json.dumps(spec), encoding="utf8")
    second = study.run(project / "restart.json", other, model=model, workers=2)
    assert second["selected_id"] == second["baseline_id"]
    assert all(d == 0 for d in second["selected_minus_baseline"].values())

    def by_design(folder):
        ledger = load_json(folder / "search.json")
        return {tuple(sorted(r["choices"].items())):
                (r["metrics"], r["failures"], r["id"] in ledger["pareto_ids"]) for r in ledger["candidates"]}

    assert by_design(project / "robust") == by_design(other)
    assert study.verify(project / "restart.json", other, model=model)["recalculated_count"] == 72

    monkeypatch.syspath_prepend(str(workspace.ROOT / "benchmarks/optimization"))
    viewer = runpy.run_path(str(workspace.ROOT / "benchmarks/optimization/compare.py"))
    output = project / "results.html"
    viewer["assemble"](output, ["robust"])
    html = output.read_text(encoding="utf8")
    saved = json.loads(html.split('<script id="data" type="application/json">')[1].split("</script>")[0])
    assert saved["cases"]["robust"]["selected_id"] == row["id"]
    assert saved["cases"]["robust"]["trace"]["first"] == 23
    assert saved["cases"]["robust"]["trace"]["order"] == [f"C{i:05d}" for i in range(1, 73)]
    assert saved["cases"]["robust"]["digest"] == file_hash(project / "robust/search.json")
    for module in ("maps", "zoning", "controller", "hourly", "duration", "sharing"):
        assert f"/* {module} */" not in html
    assert "function energyIntervals(" in html and "function loadDuration(" in html
    assert "function sharingTable(" in html and "function useGroups(" in html
    packed = project / "reading.zip"
    companion = project / "project.html"
    viewer["assemble"](packed, ["robust"], reading_copy=True, full_html=companion)
    assert companion.read_bytes() == output.read_bytes()
    with pytest.raises(FileExistsError):
        viewer["assemble"](project / "another.zip", ["robust"], reading_copy=True, full_html=companion)
    for other in (project / "brief.pdf", project / "elsewhere" / "page.html"):
        with pytest.raises(ValueError, match="sibling HTML"):
            viewer["assemble"](project / "another.zip", ["robust"], reading_copy=True, full_html=other)
    with pytest.raises(ValueError, match="dwelling study"):
        viewer["assemble"](project / "brief.html", ["robust"], building=MODEL, hourly=["robust"])
    for hourly in (["robust", "robust"], ["unlisted"]):
        with pytest.raises(ValueError, match="distinct"):
            viewer["assemble"](project / "brief.html", ["robust"], building=MODEL, hourly=hourly)
    assert not (project / "another.zip").exists() and not (project / "brief.html").exists()
    with ZipFile(packed) as archive:
        page = archive.read("Performance.html").decode()
        payload = json.loads(page.split('<script id="data" type="application/json">')[1].split("</script>")[0])
        assert payload.pop("reading") == {"files": [], "summary": False}
        assert payload == saved
        assert "Decision.pdf" not in archive.namelist()
    with pytest.raises(ValueError, match="summary PDF"):
        viewer["assemble"](project / "brief.html", ["robust"], summary_pdf=project / "brief.pdf")
    with pytest.raises(FileExistsError):
        viewer["assemble"](output, ["robust"])
    with pytest.raises(ValueError, match="survey"):
        viewer["floors"](MODEL, "bad hash")


@pytest.mark.parametrize("workers", [False, 0, -1, 9, 1.4, "2", 2])
def test_non_exact_and_invalid_concurrency_leave_no_output(project, workers):
    with pytest.raises(ValueError, match="workers"):
        study.run(project / "problem.json", project / "invalid", model=MODEL, workers=workers)
    assert not (project / "invalid").exists()


def test_lighting_density_from_geometry_and_photometry(project):
    from bsa.optimization.optics import Optics

    config = load_json(DATA / "annual-config.json")
    spec = load_json(DATA / "optics.json")
    ies = DATA.parent / "lighting/synthetic-1000cd.ies"
    optics = Optics(spec, config, ies, project)
    density = optics.config["options"]["lighting"]
    assert density["dense"] == pytest.approx(34 * 40 / 102)
    assert density["distributed"] == density["linear"] == pytest.approx(17 * 40 / 102)
    assert config["options"]["lighting"]["base"] == 12
    spec["layouts"]["dense"]["Annex"] = [1, 4]
    with pytest.raises(ValueError, match="common lighting"):
        Optics(spec, config, ies, project)


def test_recomputed_optical_failure_and_cache(project):
    from bsa.optimization.optics import Optics

    binaries = os.environ.get("BSA_TEST_RADIANCE_BIN")
    if not binaries:
        pytest.skip("Set BSA_TEST_RADIANCE_BIN to execute the optical regression")
    config = load_json(DATA / "annual-config.json")
    spec = load_json(DATA / "optics.json")
    spec["targets"]["average_lux"] = 100000
    spec["sensors"] = {name: [1, 1] for name in spec["sensors"]}
    spec["simulation"].update(ambient_bounces=1, verification_bounces=2,
                              ambient_divisions=64, verification_divisions=128)
    a = Optics(spec, config, DATA.parent / "lighting/synthetic-1000cd.ies", Path(binaries))
    result = a.check("distributed", project, False)
    assert len([f for f in result["failures"] if f.endswith("average")]) == 3
    assert result is a.check("distributed", project, False)
    assert a.check("distributed", project, True) == result
    # A rewritten CSV with an updated inner hash still disagrees with the fresh calculation.
    folder = project / "lighting/L002/R001/simulation"
    sensor_file = folder / "illuminance.csv"
    with sensor_file.open("a") as stream:
        stream.write("fake\n")
    artifact = folder / "lighting.json"
    report = load_json(artifact)
    report["artifacts"][sensor_file.name] = file_hash(sensor_file)
    artifact.write_text(json.dumps(report), encoding="utf8")
    replay = Optics(spec, config, DATA.parent / "lighting/synthetic-1000cd.ies", Path(binaries))
    with pytest.raises(ValueError, match="illuminance.csv"):
        replay.check("distributed", project, True)


def test_cli_and_real_worker(project):
    pytest.importorskip("mcp")
    from bsa.mcp_server import create_server

    cmd = [sys.executable, "-B", "-m", "bsa.cli", "optimize", "problem.json", "--model", "model.json"]
    run = subprocess.run(cmd + ["--out", "cli"], cwd=project, capture_output=True, text=True, timeout=90)
    assert run.returncode == 0, run.stderr
    cli = json.loads(run.stdout)
    dump_json(project / "preferences.json", dict(
        schema="bsa.decision/1", source="Pressure sensitivity", additional_constraints=[],
        objectives=dict(pressure_margin_pa=dict(sense="max", unit="Pa", scale=1, weight=1))))
    comparison = subprocess.run([sys.executable, "-B", "-m", "bsa.cli", "reselect", "cli", "preferences.json"],
                                cwd=project, capture_output=True, text=True, timeout=60)
    assert comparison.returncode == 0, comparison.stderr
    decision = json.loads(comparison.stdout)
    assert decision["recalculated_count"] == 0 and not decision["search_complete"]

    async def check():
        server = create_server()
        tools = {t.name: t for t in await server.list_tools()}
        kwargs = dict(problem="problem.json", model="model.json")
        for tool, target in (("bsa_optimize_design", {"out": "worker"}),
                             ("bsa_verify_optimization", {"run_dir": "worker"})):
            assert "energyplus" not in tools[tool].inputSchema["properties"]
            _, reply = await server.call_tool(tool, kwargs | target)
            assert reply["selection"] == cli["selection"]
        assert tools["bsa_reselect_design"].annotations.readOnlyHint
        _, reply = await server.call_tool("bsa_reselect_design", dict(run_dir="worker", preferences="preferences.json"))
        assert reply["selection"] == decision["selection"]
        assert reply["pareto_ids"] == decision["pareto_ids"]
        goals = dict(load_json(project / "problem.json")["policy"]["objectives"])
        dump_json(project / "regret.json", dict(
            schema="bsa.decision/1", source="Uncertain priorities", criterion="minimax_regret",
            objectives=goals, additional_constraints=[]))
        comparison = subprocess.run([sys.executable, "-B", "-m", "bsa.cli", "reselect", "cli", "regret.json"],
                                    cwd=project, capture_output=True, text=True, timeout=60)
        assert comparison.returncode == 0, comparison.stderr
        _, revised = await server.call_tool("bsa_reselect_design", dict(run_dir="worker", preferences="regret.json"))
        assert revised["ranking"] == "minimax_regret"
        for key in ("selection", "attainment", "regret", "pareto_ids"):
            assert revised[key] == json.loads(comparison.stdout)[key]
        _, original = await server.call_tool("bsa_reselect_design", dict(run_dir="worker"))
        _, batch = await server.call_tool("bsa_reselect_design", dict(
            run_dir="worker", also=["preferences.json", "regret.json"]))
        changed, uncertain = batch.pop("comparisons")
        assert batch == original and changed["selection"] == decision["selection"]
        assert uncertain == revised
        with pytest.raises(Exception, match="escapes selected project"):
            await server.call_tool("bsa_reselect_design", dict(run_dir="worker", also=["../outside.json"]))
        batch_cli = subprocess.run([sys.executable, "-B", "-m", "bsa.cli", "reselect", "cli",
                                    "--also", "preferences.json", "regret.json"],
                                   cwd=project, capture_output=True, text=True, timeout=60)
        assert batch_cli.returncode == 0, batch_cli.stderr
        assert json.loads(batch_cli.stdout)["comparisons"] == [changed, uncertain]
        assert original["selected_id"] == cli["selected_id"]
        assert original["preferences_sha256"] is None
        with pytest.raises(Exception, match="escapes selected project"):
            await server.call_tool("bsa_optimize_design", kwargs | dict(out="../escape"))

        spec = load_json(project / "problem.json")
        spec["policy"]["search"] = dict(method="exact", max_evaluations=4)
        for group in spec["air"]["sizes"].values():
            group["options"] = {group["baseline"]: group["options"][group["baseline"]]}
        dump_json(project / "pair.json", spec)
        pair = dict(problem="pair.json", model="model.json")
        _, parallel = await server.call_tool("bsa_optimize_design", pair | dict(out="pair", workers=2))
        assert parallel["search_complete"] and parallel["evaluated_count"] == 2
        _, replay = await server.call_tool("bsa_verify_optimization", pair | dict(run_dir="pair", workers=2))
        assert replay["recalculated_count"] == 2 and replay["selection"] == parallel["selection"]
        assert study.verify(project / "pair.json", project / "pair", model=MODEL) == replay
        _, limited = await server.call_tool("bsa_reselect_design", dict(run_dir="pair", benchmark_budget=1))
        assert limited["benchmark"]["trial_ids"] == ["C00001"]
        sampled = subprocess.run([sys.executable, "-B", "-m", "bsa.cli", "reselect", "pair",
                                  "--benchmark-budget", "1"], cwd=project,
                                 capture_output=True, text=True, timeout=60, check=True)
        assert json.loads(sampled.stdout) == limited

    asyncio.run(check())


def test_coupled_native(project):
    engine = os.environ.get("BSA_TEST_ENERGYPLUS")
    if not engine:
        pytest.skip("Set BSA_TEST_ENERGYPLUS for the annual IFC regression")
    opts = dict(annual=DATA / "annual-config.json", model=DATA / "supply.json",
                epw=next((DATA.parent / "annual-energy").glob("*.epw.gz")), energyplus=Path(engine))
    problem = load_json(DATA / "coupled.json")
    config = load_json(opts["annual"])
    config["options"] = {k: {"base": v["base"]} for k, v in config["options"].items()}
    opts["annual"] = project / "annual.json"
    dump_json(opts["annual"], config)
    del problem["air"]["sizes"]["supply"]["options"]["medium"]
    dump_json(project / "native.json", problem)
    out = project / "native"
    result = study.run(project / "native.json", out, workers=2, **opts)
    assert result["evaluated_count"] == 3 and result["feasible_count"] == 2
    baseline, compact, small = load_json(out / "search.json")["candidates"]
    b, c = baseline["metrics"], compact["metrics"]
    assert b["fan_pressure_pa"] < c["fan_pressure_pa"]
    assert b["ventilation_fan_kwh"] / c["ventilation_fan_kwh"] == pytest.approx(
        b["fan_pressure_pa"] / c["fan_pressure_pa"])
    assert c["duct_surface_m2"] < b["duct_surface_m2"] and not small["feasible"]
    for row in (baseline, compact):
        folder = out / row["id"]
        source = load_json(folder / "annual/source.json")
        assert source["geometry_source"]["ifc_sha256"] == file_hash(folder / "model.ifc")
        assert row["metrics"]["electricity_kwh"] == pytest.approx(sum(
            row["metrics"][name] for name in ("equipment_kwh", "lighting_kwh", "ptac_kwh", "ventilation_fan_kwh")
        ), rel=1e-6)
    assert study.verify(project / "native.json", out, **opts)["recalculated_count"] == 3
