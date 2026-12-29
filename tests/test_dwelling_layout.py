"""Survey-only model delivery must not silently substitute for annual performance."""

import asyncio
import json
import shutil
import subprocess
import sys

import pytest
from bsa.dwelling_delivery import layout
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

from bsa import candidate_evidence, dwelling_delivery, work_area, workspace
from bsa.roomair.optimization import choices, planning, sizing

SOURCE = workspace.ROOT / "examples/optimization"


@pytest.fixture
def area(monkeypatch):
    with work_area.scratch() as d:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(d))
        shutil.copy2(SOURCE / "dwelling.json", d / "model.json")
        shutil.copy2(SOURCE / "roomair-config.json", d / "options.json")
        yield d


def test_controls_reuse_the_annual_placement_and_raw_loads():
    m = load_json(SOURCE / "dwelling.json")
    c = load_json(SOURCE / "roomair-low-static.json")
    with pytest.raises(ValueError, match="zone|rooms|cover"):
        sizing.prepare(m, c)
    c["heating_groups"] = dict(one=["Z001"], two=["Z002"])
    settings = {"heating.one": "warm", "heating.two": "base", "cooling": "base", "equipment": "minimum"}
    brief, selected, plan, records, result, failures = sizing.prepare(m, c, settings)
    baseline, rank = choices.resolve(c, settings)
    assert selected == settings and baseline == brief
    assert planning.plan(m, baseline, rank)[1] == plan
    assert not result["annual_simulated"] and not failures
    assert result["installed_cooling_kw"] == pytest.approx(4.8)
    assert [r["heat_c"] for r in records] == [23, 22.8]
    for r in records:
        assert r["load_cooling_w"] == pytest.approx(r["load_sensible_w"] + r["load_latent_w"])
        assert r["required_cooling_w"] == pytest.approx(r["load_cooling_w"] * r["margin_factor"])
        assert "energyplus_m2" not in r and "outside_or_unavailable_h" not in r


def test_reject_unusable_selections_before_creating_output(area):
    args = dict(config=area / "options.json", targets=["ifc"])
    for n, value in enumerate((None, {}, {"weather": "external.epw"}, {"heating": "warm"})):
        f = area / f"selection-{n}.json"
        dump_json(f, value)
        with pytest.raises(ValueError):
            layout.run(area / "model.json", area / "out", settings=f, **args)
    with pytest.raises(ValueError, match="room control"):
        layout.run(area / "model.json", area / "out", settings=area.parent / "outside.json", **args)
    for only in ("exchange", "gbxml"):
        with pytest.raises(ValueError, match="engineering"):
            layout.run(area / "model.json", area / "out", config=area / "options.json", targets=[only])
    assert not (area / "out").exists()


def test_baseline_holds_and_rehashed_evidence(area):
    pytest.importorskip("ifcopenshell")
    pytest.importorskip("reportlab")
    target = area / "out"
    settings = load_json(area / "options.json")["baseline"]
    original = area / "model.json"
    args = dict(config=area / "options.json", targets=["ifc"])
    result = layout.run(original, target, **args)
    assert result["candidate"] == settings
    assert not result["annual_simulated"] and not result["design_accepted"]
    assert not (target / "performance.json").exists()
    assert "metrics" not in result and "hours" not in result
    assert result["installation"]["height_failures"] == ["Z001", "Z002"]
    assert result["schema"] == layout.Layout.report_schema
    assert dict(result, replayed=True) == layout.verify(original, target, **args)
    with pytest.raises(ValueError, match="schema"):
        dwelling_delivery._prior(target)
    with pytest.raises(ValueError, match="book"):
        layout.verify(original, target, **args, book=True)

    file = target / "loads.json"
    data = load_json(file)
    data["zones"][0]["required_heating_w"] += 1
    file.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        layout.verify(original, target, **args)
    index = target / candidate_evidence.INDEX
    manifest = load_json(index)
    manifest["files"]["loads.json"] = file_hash(file)
    index.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="loads.json"):
        layout.verify(original, target, **args)


def test_exchange_profile_does_not_require_mesh_sections_or_openstudio(area):
    pytest.importorskip("ifcopenshell")
    pytest.importorskip("reportlab")
    # Fresh interpreter so the full development environment cannot mask eager imports.
    script = """
import sys
from pathlib import Path
sys.modules.update(trimesh=None, openstudio=None)
sys.path[:0] = [sys.argv[1], str(Path(sys.argv[1]) / "src")]
from scripts.check_model_exchange import check_rooms
result = check_rooms(Path(sys.argv[2]))
assert result["replayed"] and result["pages"] == 10
"""
    subprocess.run(
        [sys.executable, "-I", "-B", "-c", script, str(workspace.ROOT), str(area / "isolated")],
        cwd=area,
        check=True,
        timeout=150,
    )


def test_installed_room_example_includes_no_simulated_energy(area):
    pytest.importorskip("ifcopenshell")
    pdf = pytest.importorskip("pypdf")
    pytest.importorskip("reportlab")
    from scripts.check_model_exchange import check_rooms

    result = check_rooms(area / "sample")
    assert result["pages"] == 10 and result["replayed"] and not result["annual_simulated"]
    doc = pdf.PdfReader(result["example_set"])
    assert len(doc.pages) == 10
    text = doc.pages[0].extract_text()
    assert "NO ANNUAL SIMULATION" in text and "LATENT" in text
    assert "kWh" not in text and "GLASS m2" in text
    assert sum(len(p.annotations or []) for p in doc.pages) == 30


def test_no_solver_in_survey_mcp_route(area, monkeypatch):
    pytest.importorskip("mcp")
    from mcp.server.fastmcp.exceptions import ToolError

    from bsa import mcp_server, worker_transport

    calls = []

    def track(route, args, kwargs, **options):
        calls.append((route, args, kwargs))
        return {"annual_simulated": False}

    monkeypatch.setattr(worker_transport, "invoke", track)
    server = mcp_server.create_server()

    async def check():
        listing = {t.name: t for t in await server.list_tools()}
        for action, dest, op in (("issue", "out", "run"), ("verify", "run_dir", "verify")):
            name = f"bsa_{action}_dwelling_layout"
            tool = listing[name]
            assert tool.annotations.readOnlyHint == (op == "verify")
            assert not set(tool.inputSchema["properties"]) & {"energyplus", "epw", "candidate", "blender"}
            args = dict(
                model="model.json", config="options.json", targets=["ifc"], book=True, **{dest: "issued"}
            )
            with pytest.raises(ValueError, match="Unknown tool argument"):
                await server.call_tool(name, dict(args, energyplus="document.exe"))
            with pytest.raises(ToolError):
                await server.call_tool(name, dict(args, settings="../escape"))
            await server.call_tool(name, args)
            route, paths, options = calls[-1]
            assert route == "bsa.dwelling_delivery.layout." + op
            assert paths == (area / "model.json", area / "issued")
            assert options["settings"] is None and "energyplus" not in options
        assert len(calls) == 2

    asyncio.run(check())
