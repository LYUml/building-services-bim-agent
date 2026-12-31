"""Native annual, electrical, EPANET and mixed IFC replay on a small search."""

import asyncio
import csv
import json
import os
from pathlib import Path
from shutil import copyfile, copytree

import pytest

from bsa import building_design_workflow as building, work_area, workspace
from bsa.readback.codec import load_json, dump_json

EXAMPLES = workspace.ROOT / "examples"
DEMO = EXAMPLES / "optimization"
OFFICE = EXAMPLES / "routing-site/office.ifc"
EPW = EXAMPLES / "annual-energy/USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw.gz"
ENGINE = os.getenv("BSA_TEST_ENERGYPLUS")


def sample(folder):
    air = load_json(DEMO / "office-annual-distribution.json")
    services = load_json(DEMO / "office-services.json")
    annual = load_json(DEMO / "annual-config.json")
    for opt in annual["baseline"]:
        annual["options"][opt] = {"base": annual["options"][opt]["base"]}
    hardware = air["distribution"]
    hardware["fans"].pop("high")
    del hardware["sizing"]["compact"], hardware["sizing"]["large"]
    del hardware["operation"]["lighting"]
    air["policy"]["constraints"] = air["policy"]["constraints"][:2]
    for item in (air, services["water"], services["power"]):
        item.get("site", item)["connections"].update(source_count=1, terminals_per_room=2)
        item["routing"].update(paths_per_exit=1, max_sources=1, layouts_per_assignment=2)
    services["water"]["levels_m"] = [2.30]
    services["power"]["levels_m"] = [2.89]
    for name, obj in [("air", air), ("services", services), ("annual", annual)]:
        dump_json(folder / (name + ".json"), obj)
    return dict(air=folder / "air.json", brief=folder / "services.json",
                annual=folder / "annual.json", epw=EPW, energyplus=Path(ENGINE))


@pytest.fixture(scope="module")
def job():
    if not ENGINE:
        pytest.skip("An explicit EnergyPlus 25.2 engine is required")
    for module in ("wntr", "scipy", "ifcopenshell"):
        pytest.importorskip(module)
    with work_area.scratch() as folder, pytest.MonkeyPatch.context() as env:
        env.setenv("BSA_PROJECT_ROOT", str(folder))
        out = folder / "embedded"
        config = sample(folder)
        result = building.run(OFFICE, out, **config)
        yield folder, config, out, result


def test_integrated_replay_balances_against_physical_meters(job):
    folder, config, out, result = job
    assert building.verify(OFFICE, out, **config) == result
    assert result["stop"] == "generated_combinations_exhausted"
    assert not result["complete_grid"] and not result["design_accepted"]
    assert result["source_designs"] == 2 and result["profiles"] == 1
    assert result["counts"]["eligible"] == 80
    assert result["winners"]["capital"] != result["winners"]["electricity"]
    assert result["winners"]["lcc.cheap"] != result["winners"]["lcc.dear"]
    with (out / "combinations.csv").open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    proof = load_json(out / "optimality.json")
    assert set(proof["outcomes"]) == result["winners"].keys()
    labels = dict(capital="initial_cost", electricity="electricity_kwh", minimax_regret="max_regret")
    for key, objective in proof["outcomes"].items():
        best = min(float(row[labels.get(key, key)]) for row in rows)
        assert objective["bound"] == pytest.approx(best)
        assert objective["primal"] == pytest.approx(best)
        assert objective["gap"] == 0
    for record in result["issued"]:
        root = out / record["id"]
        assert record["hours"] == 8760 and record["minimum_gap_m"] >= .035 - 1e-8
        network = load_json(root / "network.json")
        variant = network["variant"]
        hourly = network["hourly_electrical"]
        engine = out / "air-study/annual" / variant["annual_job"] / "result.json"
        original = load_json(engine)["metrics"]["electricity_kwh"]
        assert hourly["import_kwh"] == pytest.approx(
            original + hourly["cable_loss_kwh"] + variant["booster_kwh"])
        assert hourly["import_peak_kw"] == pytest.approx(variant["peak_electric_kw"])
        assert variant["water_m3"] == pytest.approx(.39 * 3.6 * 2 * 365)
        for tree in network["epanet"]:
            assert tree["runtime_version"] == 20200
            assert max(tree["terminal_head_difference_m"].values()) < .001


def test_smaller_coordination_table_replays_full_meters_and_original_ids(job):
    folder, config, out, result = job
    brief = load_json(config["brief"])
    brief["coordination"] = dict(method="strict_dominance", source="Compare to the full annual joint study.")
    path = folder / "witnesses.json"
    dump_json(path, brief)
    dest = folder / "witnesses"
    args = dict(brief=path, air_study=out / "air-study")
    reduced = building.run(OFFICE, dest, **args)
    assert reduced == building.verify(OFFICE, dest, **args)
    for field in ("selection", "winners", "ties", "pareto_count", "issued"):
        assert reduced[field] == result[field]
    assert load_json(dest / "ranking.json") == load_json(out / "ranking.json")
    counts = reduced["counts"]
    assert counts["eligible"] == counts["retained"] + counts["strictly_dominated"] == 80
    assert load_json(dest / "optimality.json")["full_product"]["eligible"] == 80
    with (dest / "combinations.csv").open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == counts["retained"]
    assert all(int(row["equal_electricity_count"]) > 0 for row in rows)
    report = (dest / "report.html").read_text(encoding="utf8")
    assert "All eligible combinations" not in report and "dominance.json" in report
    assert "D.energyTies" in report
    assert reduced["coordination"]["annual"]["jobs"] == 1
    assert reduced["coordination"]["routing"]["A"]["admitted"] == 2
    assert load_json(dest / "dominance.json")["pairs"]


def test_clearance_diagnostics_are_separate_from_the_issued_models(job):
    folder, config, out, original = job
    brief = load_json(config["brief"])
    trial = folder / "gap-trials"
    trial.mkdir()
    path, dest = trial / "brief.json", trial / "assessment"
    brief["coordination"] = dict(method="strict_dominance", source="Study clearances in SI units.",
                                 clearance_checks_m=[1.0, .03500005, .04])
    dump_json(path, brief)
    args = dict(brief=path, air_study=out / "air-study")
    summary = building.run(OFFICE, dest, **args)
    assert summary == building.verify(OFFICE, dest, **args)
    assert summary["selection"] == original["selection"] and summary["issued"] == original["issued"]
    study = load_json(dest / "clearance-study.json")
    steps = study["trials"]
    assert [s["required_m"] for s in steps] == [.035, .03500005, .04, 1.0]
    assert steps[0]["selection"]["air"] == summary["selection"]["air"]
    assert steps[0]["hourly_check"]["samples"] == 8760
    assert steps[-1]["selection"] is None and steps[-1]["status"] == "no_coordinated_choice"
    with (dest / "clearance-study.csv").open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 4 and rows[-1]["power"] == ""
    assert rows[0]["closest"] == " / ".join(steps[0]["reservation_check"]["closest"])
    page = (dest / "report.html").read_text(encoding="utf8")
    assert "No coordinated choice" in page and 'href="clearance-study.csv"' in page
    assert 'href="clearance-study.json"' in page and "diagnostics without issued" in page


def test_native_classes_and_distinct_pipe_and_cable_diameters(job):
    import ifcopenshell

    _, _, out, result = job
    root = out / result["selected_id"]
    original = ifcopenshell.open(str(root / "combined.ifc"))
    native = load_json(root / "readback.json")
    assert native["geometry"]["express_findings"] == 0
    assert native["references"] == 5 and native["comparison"]["status"] == "preserved"
    assert 2 * native["counts"]["joints"] == len(original.by_type("IfcDistributionPort"))
    assert set(native["membership"]["systems"].values()) == {"VENTILATION", "ELECTRICAL", "WATERSUPPLY"}
    for role in ("IfcDuctSegment", "IfcPipeSegment", "IfcCableSegment", "IfcJunctionBox"):
        assert original.by_type(role)
    for mark, item in load_json(root / "sections.json").items():
        assert item["OuterDiameter_m"] < item["ReservedDiameter_m"]
        if mark.startswith("E-"):
            assert item["DutyService"] == "electrical"
            assert item["Connected_kW"] > 0 and item["DesignCurrent_A"] > 0
            assert "Bore_m" not in item
        else:
            service = "water_distribution" if mark.startswith("W-") else "supply_air"
            assert item["DutyService"] == service
            assert item["Bore_m"] < item["OuterDiameter_m"]
            assert "Connected_kW" not in item


def test_reject_substitution_and_tampering(job):
    folder, config, out, result = job
    with pytest.raises(ValueError, match="fresh"):
        building.run(OFFICE, out, **config)
    with pytest.raises(ValueError, match="separate"):
        building.run(OFFICE, out / "air-study/new", brief=config["brief"], air_study=out / "air-study")
    changed = folder / "changed.ifc"
    changed.write_bytes(OFFICE.read_bytes() + b" ")
    with pytest.raises(ValueError, match="building differs"):
        building.run(changed, folder / "other", brief=config["brief"], air_study=out / "air-study")
    path = out / result["selected_id"] / "combined.ifc"
    original = path.read_bytes()
    try:
        path.write_bytes(original + b" ")
        with pytest.raises(ValueError, match="inventory"):
            building.verify(OFFICE, out, **config)
    finally:
        path.write_bytes(original)


def test_linked_trial_rechecks_the_request_and_hourly_sql_even_with_updated_hashes(job):
    from bsa.building_design_workflow.annual_records import Records
    from bsa.source_refs import file_hash

    folder, config, out, _ = job
    source = copytree(out / "air-study", folder / "linked-inputs")
    problem = load_json(source / "problem.json")
    saved = load_json(source / "search.json")
    row = saved["candidates"][0]
    records = Records(source, OFFICE, saved, problem)
    trees, cases = records.domain.assemble(row["choices"])
    uid = records.job(row, trees, cases)
    trial = source / "annual" / uid
    settings = records.index["requests"][uid]["zones"]
    settings["Office"]["pressure_pa"] += 1
    with pytest.raises(ValueError, match="annual request"):
        records.job(row, trees, cases)
    settings["Office"]["pressure_pa"] -= 1

    def replace(name, data):
        path = source / name
        path.write_text(json.dumps(data), encoding="utf8")
        return file_hash(path)

    # Preserve every outer inventory and both occurrences of the reported value.
    # None of these quantities enters the sample's objectives or constraints.
    manifest = load_json(source / "manifest.json")
    index = load_json(source / "simulations.json")
    evidence = load_json(trial / "evidence.json")
    result = load_json(trial / "result.json")
    key = "heating_thermal_kwh"
    altered = result["metrics"][key] + 1
    result["metrics"][key] = index["results"][uid]["metrics"][key] = altered
    for r in saved["candidates"]:
        r["metrics"][key] = altered
    prefix = "annual/" + uid + "/"
    evidence["files"]["result.json"] = replace(prefix + "result.json", result)
    manifest["artifacts"][prefix + "result.json"] = evidence["files"]["result.json"]
    for name, record in [(prefix + "evidence.json", evidence), ("simulations.json", index), ("search.json", saved)]:
        manifest["artifacts"][name] = replace(name, record)
    replace("manifest.json", manifest)
    with pytest.raises(ValueError, match="annual SQL result"):
        building.run(OFFICE, folder / "repackaged", brief=config["brief"], air_study=source)

    # Quantities cannot quietly change to a different physical unit either.
    saved["units"][key] = "kW"
    with pytest.raises(ValueError, match="distribution and annual units"):
        Records(source, OFFICE, saved, problem)


def test_impossible_capital_and_clearance_do_not_recommend_a_design(job):
    folder, config, out, _ = job
    for change, reason in (("capital", "over_capital_budget"), ("clearance", "no_common_clearance"),
                           ("reduced", "over_capital_budget")):
        spec = load_json(config["brief"])
        if change == "reduced":
            spec["coordination"] = dict(method="strict_dominance", source="Over-budget replay.")
            spec["water"]["routing"]["layouts_per_assignment"] = 1
        if change in ("capital", "reduced"):
            spec["policy"]["capital_budget"] = 0
        else:
            spec["clearance_m"] = 100
        brief = folder / (change + ".json")
        dump_json(brief, spec)
        settings = dict(brief=brief, air_study=out / "air-study")
        r = building.run(OFFICE, folder / change, **settings)
        assert r["stop"] == reason and r["selection"] is None and not r["issued"]
        assert building.verify(OFFICE, folder / change, **settings) == r
        if change == "reduced":
            counts = r["counts"]
            assert counts["retained"] == 0 and counts["rejected_by_budget"] == counts["coordinated"]
            layer = r["coordination"]["routing"]["W1"]
            assert layer["requested"]["layouts_per_assignment"] == layer["admitted"] == 1
            assert r["certificate"] == "infeasible"
            assert not list((folder / change).glob("J*"))


def test_no_route_cannot_mask_truncated_annual_evidence(monkeypatch):
    from bsa.source_refs import file_hash

    if not ENGINE:
        pytest.skip("An explicit EnergyPlus 25.2 engine is required")
    pytest.importorskip("ifcopenshell")
    with work_area.scratch() as folder:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(folder))
        config = sample(folder)
        air = load_json(config["air"])
        air["routing"].update(max_sources=1, max_rooms_per_source=2)
        config["air"] = folder / "blocked.json"
        dump_json(config["air"], air)
        out = folder / "empty"
        result = building.run(OFFICE, out, **config)
        assert result["stop"] == "no_eligible_annual_design"
        assert result["source_designs"] == 0 and result["selected_id"] is None
        assert not result["issued"] and building.verify(OFFICE, out, **config) == result
        source = out / "air-study"
        path = source / "search.json"
        ledger = load_json(path)
        ledger.update(evaluated_count=1, selected_id="C00001")
        path.write_text(json.dumps(ledger), encoding="utf8")
        manifest = source / "manifest.json"
        receipt = load_json(manifest)
        receipt["artifacts"]["search.json"] = file_hash(path)
        manifest.write_text(json.dumps(receipt), encoding="utf8")
        with pytest.raises(ValueError, match="empty distribution history"):
            building.run(OFFICE, folder / "linked", brief=config["brief"], air_study=source)


def test_mcp_can_bind_an_existing_annual_study(job):
    pytest.importorskip("mcp")
    from bsa.mcp_server import create_server

    folder, config, _, original = job
    copyfile(OFFICE, folder / "model.ifc")
    spec = load_json(config["brief"])
    spec["policy"].update(criterion="minimax_regret", capital_budget=5200)
    dump_json(folder / "limited.json", spec)

    async def check():
        server = create_server()
        params = dict(model="model.ifc", brief="limited.json", air_study="embedded/air-study")
        _, result = await server.call_tool("bsa_optimize_building", dict(params, out="linked"))
        _, replay = await server.call_tool("bsa_verify_building_optimization", dict(params, run_dir="linked"))
        assert result["selection"] == replay["selection"]
        assert result["selection"]["initial_cost"] <= 5200
        assert result["annual_source"] == "linked" and result["counts"]["rejected_by_budget"]
        assert result["selected_id"] == result["winners"]["minimax_regret"]
        assert original["selection"]["initial_cost"] > 5200
    asyncio.run(check())


@pytest.mark.parametrize("profile", [False, True])
def test_joint_viewer_snapshot_preserves_decision_and_notice(monkeypatch, profile):
    from bsa.building_design_workflow import report

    summary = dict(selected_id=None)
    if profile:
        summary.update(annual_rejections={"load < minimum": 2}, room_count=4, bundled_epw=True)
    values = dict(summary=summary, source="</script>")
    expected = report.html(values)
    with work_area.scratch() as folder:
        for name in ("index.html", "theme.css", "plan.js", "graph.js", "viewer.js"):
            copyfile(report._ROOT / name, folder / name)
        monkeypatch.setattr(report, "_ROOT", folder)
        frozen = report.snapshot()
        (folder / "viewer.js").write_text("changed", encoding="utf8")
        assert report.html(values) != expected
        template = folder / "index.html"
        template.write_text(template.read_text(encoding="utf8").replace('id="no"', 'id="other"'),
                            encoding="utf8")
        with pytest.raises(ValueError, match="exactly one"):
            report.snapshot()
        page = report.html(values, viewer=frozen)
        assert page == expected
        assert (b"load &lt; minimum" in page) == profile
        assert b"\\u003c/script>" in page


def test_reduced_view_cannot_omit_tie_or_coverage_notices():
    from bsa.building_design_workflow import report

    values = dict(summary=dict(coordination={}, counts=dict(eligible=24, retained=4)))
    frozen = report.snapshot()
    page = report.html(values, viewer=frozen)
    assert b"show 4 of 24" in page and b"D.energyTies" in page
    for anchor in ('function numTies(){', 'All eligible combinations', 'No such eligible ID.'):
        with pytest.raises(ValueError, match="coordination viewer slot"):
            report.html(values, viewer=frozen.replace(anchor, "other"))
