"""The fixed-connection screen consumes explicit source inputs but cannot issue a design."""

import argparse
import asyncio
import json
from shutil import copyfile

import pytest

from bsa import building_design_workflow as building, optimization_cli, work_area, workspace
from bsa.building_design_workflow import connection_page, connection_review
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash

EXAMPLES = workspace.ROOT / "examples"
OFFICE = EXAMPLES / "routing-site/office.ifc"
BRIEF = EXAMPLES / "optimization/office-services.json"
AIR = EXAMPLES / "optimization/office-annual-distribution.json"


@pytest.fixture
def home(monkeypatch):
    pytest.importorskip("ifcopenshell")
    pytest.importorskip("shapely")
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


def _save(root, name, data):
    path = root / name
    path.write_text(json.dumps(data), encoding="utf8")
    return path


def _parser():
    parser = argparse.ArgumentParser()
    optimization_cli.configure(parser.add_subparsers())
    return parser


def test_cli_keeps_existing_profile_and_formal_arguments_separate():
    parser = _parser()
    common = ["optimize-building", "model.ifc", "--out", "fresh"]
    manual = ["--brief", "services.json"]
    args = parser.parse_args(common + manual + ["--air", "supply.json", "--epw", "weather.epw"])
    assert not args.prepare_only and args.air.name == "supply.json" and args.epw.name == "weather.epw"
    args = parser.parse_args(common + manual + ["--air-study", "verified"])
    assert not args.prepare_only and args.air_study.name == "verified" and args.air is None
    args = parser.parse_args(common + ["--profile", "office", "--prepare-only"])
    assert args.prepare_only and args.profile == "office" and args.brief is None and args.air is None
    with pytest.raises(SystemExit):
        parser.parse_args(common + manual + ["--profile", "office"])
    with pytest.raises(SystemExit):
        parser.parse_args(common + manual + ["--air", "a", "--air-study", "prior"])


def test_ifc_study_replays_via_cli_without_network_or_annual_solver(home, monkeypatch, capsys):
    from bsa import design_search_workflow, service_routes
    # Bind the domain's direct import before patching the public route function.
    # Otherwise a lazy import can retain the forbidden stub after teardown.
    from bsa.system_design import domain

    def forbidden(*args, **kwargs):
        pytest.fail("A connection review invoked the routing or annual search")

    monkeypatch.setattr(design_search_workflow, "run", forbidden)
    monkeypatch.setattr(design_search_workflow, "verify", forbidden)
    monkeypatch.setattr(service_routes, "generate", forbidden)
    monkeypatch.setattr(domain, "generate", forbidden)
    out = home / "screen"
    argv = ["optimize-building", str(OFFICE), "--brief", str(BRIEF), "--air", str(AIR), "--prepare-only"]
    for option in ("--out", "--verify"):
        args = _parser().parse_args(argv + [option, str(out)])
        assert args.project_handler(args) == 0
        result = json.loads(capsys.readouterr().out)
        assert result == load_json(out / "summary.json")
        assert result["upper_m"] == pytest.approx(.285)
        assert result["measured_ifc_types"]["IfcSpace"] == 3
        assert result["measured_ifc_types"]["IfcElectricDistributionBoard"] == 1
        assert result["plane_combinations"] == 4 and not result["site_failures"]
        assert result["checks"][0]["not_ruled_out"] == [1, 2]
        assert result["selected_id"] is None and not result["design_accepted"]
    assert not list(out.rglob("*.ifc")) and not (out / "air-study").exists()
    for key, total, unit in (("A", 51, "L/s"), ("W1", .39, "L/s"), ("E2", 8.5, "kW")):
        site = load_json(out / (key + "-site.json"))
        entry = result["layers"][key]
        assert sum(entry["room_duties"].values()) == pytest.approx(total)
        assert entry["duty_unit"] == unit and entry["duty_source"] == site["brief"]["service"]["source"]
        assert entry["connection_source"] == site["brief"]["connections"]["source"]
    report = (out / "report.html").read_text(encoding="utf8")
    assert connection_page.render(load_json(out / "summary.json"),
                                  load_json(out / "connection-limits.json")) == (out / "report.html").read_bytes()
    assert "A/W1/E2" in report and "A/W2/E1" in report and "0.0001 mm" in report
    assert "connection-limits.json" in report and "connection-limits.csv" in report


def test_mcp_connection_screen_replays_and_names_unavoidable_overlap(home):
    pytest.importorskip("mcp")
    from bsa.mcp_server import create_server

    copyfile(OFFICE, home / "floor.ifc")
    copyfile(AIR, home / "air.json")
    spec = load_json(BRIEF)
    spec["power"]["levels_m"] = spec["water"]["levels_m"] = [2.45]
    _save(home, "services.json", spec)

    async def invoke():
        server = create_server()
        params = dict(model="floor.ifc", brief="services.json", air="air.json", prepare_only=True)
        _, first = await server.call_tool("bsa_optimize_building", dict(params, out="review"))
        _, check = await server.call_tool("bsa_verify_building_optimization", dict(params, run_dir="review"))
        assert first == check == load_json(home / "review/summary.json")
        assert first["checks"][0]["status"] == "excluded_by_reserved_connections"
        assert not first["checks"][0]["not_ruled_out"] and not first["design_accepted"]

    asyncio.run(invoke())


def test_transit_space_is_not_a_water_demand_but_power_must_cover_annual_rooms(home):
    spec = load_json(BRIEF)
    water = spec["water"]["service"]
    water["transit_kinds"] = ["Annex"]
    del water["by_kind_l_s"]["Annex"]
    args = dict(air=AIR, brief=_save(home, "services.json", spec), prepare_only=True)
    result = building.run(OFFICE, home / "desk", **args)
    assert len(result["layers"]["W1"]["room_duties"]) == 2
    proof = load_json(home / "desk/connection-limits.json")
    annex = load_json(home / "desk/W1-site.json")["transit_rooms"][0]["id"]
    for row in proof["planes"]:
        group, = [g for g in row["groups"] if g["room"] == annex]
        assert {v["service"] for v in group["witness"].values()} == {"air", "power"}
    power = spec["power"]["service"]
    power["transit_kinds"] = ["Annex"]
    del power["by_kind_kw"]["Annex"]
    args["brief"] = _save(home, "power.json", spec)
    with pytest.raises(ValueError, match="every annual room"):
        building.run(OFFICE, home / "wrong", **args)


def test_explicit_inputs_only_and_no_path_or_workflow_alias(home):
    args = dict(air=AIR, brief=BRIEF, prepare_only=True)
    out = home / "fresh"
    for override in [dict(brief=None), dict(air=None), dict(air_study=home), dict(air_study=home, air=None),
                     *[{k: home} for k in ("annual", "epw", "energyplus", "radiance_bin", "optics", "ies")]]:
        with pytest.raises(ValueError, match="only a brief and air problem"):
            building.run(OFFICE, out, **(args | override))
    with pytest.raises(ValueError, match="either a profile"):
        building.run(OFFICE, out, **args, profile="office")
    with pytest.raises(ValueError, match="annual air problem"):
        building.run(OFFICE, out, **(args | dict(air=home)))
    with pytest.raises(ValueError, match="services brief"):
        building.run(OFFICE, out, **(args | dict(brief=home / "missing.json")))
    assert not out.exists()
    out.mkdir()
    copyfile(AIR, out / "inside.json")
    with pytest.raises(ValueError, match="separate"):
        building.run(OFFICE, out, **(args | dict(air=out / "inside.json")))
    with pytest.raises(ValueError, match="fresh"):
        building.run(OFFICE, out, **args)
    assert list(out.iterdir()) == [out / "inside.json"]


def test_mismatched_units_air_scope_and_original_solid_are_rejected(home):
    import ifcopenshell

    spec = load_json(BRIEF)
    fields = spec["water"]["service"]
    fields["by_kind_kw"] = fields.pop("by_kind_l_s")
    with pytest.raises(ValueError, match="Incorrect room duty unit"):
        building.run(OFFICE, home / "bad", brief=_save(home, "bad-unit.json", spec), air=AIR, prepare_only=True)
    problem = load_json(AIR)
    problem["distribution"]["operation"]["zones"].popitem()
    with pytest.raises(ValueError, match="annual room coverage"):
        building.run(OFFICE, home / "bad", brief=BRIEF, air=_save(home, "zones.json", problem), prepare_only=True)
    # Even a fresh matching source checksum cannot substitute for a measurable obstacle.
    native = ifcopenshell.open(str(OFFICE))
    native.by_type("IfcBuildingElementProxy")[0].Representation = None
    altered = home / "missing.ifc"
    native.write(str(altered))
    with pytest.raises(ValueError, match="SHA-256"):
        building.run(altered, home / "bad", brief=BRIEF, air=AIR, prepare_only=True)
    problem = load_json(AIR)
    problem["site"]["model"]["sha256"] = file_hash(altered)
    with pytest.raises(ValueError, match="solid|representation"):
        building.run(altered, home / "bad", brief=BRIEF, air=_save(home, "new.json", problem), prepare_only=True)
    assert not (home / "bad").exists()


def test_reverification_rebuilds_from_sources_despite_resealed_inventory(home):
    out = home / "review"
    paths = [home / name for name in ("office.ifc", "brief.json", "air.json")]
    for src, dest in zip((OFFICE, BRIEF, AIR), paths, strict=True):
        copyfile(src, dest)
    model, brief, air = paths
    args = dict(brief=brief, air=air, prepare_only=True)
    building.run(model, out, **args)
    for path in paths:
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        with pytest.raises(ValueError, match="connection study inputs"):
            building.verify(model, out, **args)
        path.write_bytes(original)
    manifest = load_json(out / "manifest.json")
    for name in ("A-site.json", "connection-limits.json", "report.html"):
        path = out / name
        original = path.read_bytes()
        altered = original + b" "
        path.write_bytes(altered)
        with pytest.raises(ValueError, match="inventory"):
            building.verify(model, out, **args)
        manifest["artifacts"][name] = file_hash(path)
        _save(out, "manifest.json", manifest)
        with pytest.raises(ValueError, match="distribution evidence"):
            building.verify(model, out, **args)
        assert path.read_bytes() == altered
        path.write_bytes(original)
        manifest["artifacts"][name] = file_hash(path)
        _save(out, "manifest.json", manifest)


def test_changed_inputs_during_preparation_never_get_a_receipt(home, monkeypatch):
    air = home / "source.json"
    copyfile(AIR, air)
    original = connection_review._layers

    def drifting(*args):
        result = original(*args)
        air.write_bytes(air.read_bytes() + b" ")
        return result

    monkeypatch.setattr(connection_review, "_layers", drifting)
    with pytest.raises(ValueError, match="during calculation"):
        building.run(OFFICE, home / "changed", brief=BRIEF, air=air, prepare_only=True)
    assert not (home / "changed/manifest.json").exists()
