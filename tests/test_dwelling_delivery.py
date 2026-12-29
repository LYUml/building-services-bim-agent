"""Exercise project path policy, native issue, replay and rejection of resealed changes."""

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from bsa.dwelling_delivery import floors
from bsa.dwelling_delivery.inputs import Inputs
from bsa.model_adapters import ENGINEERING_TARGETS
from bsa.readback.codec import load_json
from bsa.source_refs import file_hash

from bsa import candidate_evidence, dwelling_delivery, work_area, workspace
from bsa.roomair.optimization import build

ROOT = workspace.ROOT
MODEL = ROOT / "examples/optimization/dwelling.json"
CONFIG = ROOT / "examples/optimization/roomair-config.json"


@pytest.fixture
def area(monkeypatch):
    with work_area.scratch() as d:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(d))
        yield d


@pytest.mark.parametrize(
    "targets,draw_from",
    [
        ([], None),
        (["ifc", "ifc"], None),
        (["gbxml", "moosas"], None),
        (["exchange"], None),
        (["ifc", "moosas"], "moosas"),
        (["dxf"], "ifc"),
        (["revit"], None),
    ],
)
def test_require_saved_engineering_drawing_source(targets, draw_from):
    with pytest.raises(ValueError):
        floors.Options.select(targets, draw_from=draw_from)


def test_scope_and_defaults():
    from bsa import readback_cli

    opts = floors.Options.select(["gbxml", "ifc", "sketchup"])
    assert opts.drawing_source == "ifc"
    assert (
        floors.Options.select(["gbxml", "ifc", "sketchup"], draw_from="sketchup").drawing_source == "sketchup"
    )
    parser = argparse.ArgumentParser()
    readback_cli.configure(parser.add_subparsers(dest="command"))
    base = [
        "readback",
        "dwelling",
        "candidate",
        "--config",
        "c",
        "--model",
        "m",
        "--epw",
        "e",
        "--energyplus",
        "exe",
        "--to",
        "ifc",
        "--verify",
        "dir",
    ]
    args = parser.parse_args(base)
    assert args.verify == Path("dir") and args.out is None and not args.book
    assert parser.parse_args([*base, "--book"]).book
    with pytest.raises(SystemExit):
        parser.parse_args([*base, "--out", "different"])
    with pytest.raises(SystemExit):
        parser.parse_args([*base, "--draw-from", "gbxml"])


def test_reject_mixed_evidence_and_runtime_before_writing(area):
    folder = area / "evidence"
    folder.mkdir()
    files = dict(model=MODEL, config=CONFIG, epw=area / "weather", energyplus=Path(sys.executable))
    files["epw"].write_text("test")
    with pytest.raises(ValueError, match="separate"):
        Inputs.select(folder, folder / "deliver", **files)
    out = area / "deliver"
    with pytest.raises(ValueError, match="absolute"):
        Inputs.select(folder, out, **dict(files, energyplus="from-config.exe"))
    with pytest.raises(ValueError, match="project"):
        Inputs.select(folder, out, **dict(files, model=area.parent / "unauthorized.json"))
    with pytest.raises(ValueError, match="evidence"):
        dwelling_delivery.run(folder, out, targets=["ifc"], **files)
    assert not out.exists()


def test_in_place_seal_refuses_unexpected_objects_or_hash_changes(area):
    root = area / "trial"
    root.mkdir()
    d = root / "floor-01"
    d.mkdir()
    p = d / "model.json"
    p.write_text("demo")
    inv = candidate_evidence.Inventory(dwelling_delivery.SCHEMA, ("floor-01/model.json",))
    file = d / "misc.txt"
    file.write_text("extra")
    with pytest.raises(ValueError, match="Unexpected"):
        inv.seal(root)
    assert not (root / "evidence.json").exists()
    file.unlink()
    digest = inv.seal(root)
    assert digest == dwelling_delivery._prior(root)
    with pytest.raises(ValueError, match="Unexpected"):
        inv.seal(root)
    p.write_text("changed")
    with pytest.raises(ValueError, match="hash"):
        dwelling_delivery._prior(root)


def test_mcp_names_and_host_only_engine(area, monkeypatch):
    pytest.importorskip("mcp")
    from mcp.server.fastmcp.exceptions import ToolError

    from bsa import mcp_server, worker_transport

    calls = []

    def track(operation, args, kwargs, **options):
        calls.append((operation, args, kwargs))
        return {"design_accepted": False}

    monkeypatch.setattr(worker_transport, "invoke", track)
    exe = Path(sys.executable)
    server = mcp_server.create_server(execute_options={"energyplus": exe})

    async def check():
        index = {t.name: t for t in await server.list_tools()}
        for action, folder, op in (("issue", "out", "run"), ("verify", "run_dir", "verify")):
            name = f"bsa_{action}_dwelling_model"
            d = index[name]
            assert d.annotations.readOnlyHint == (op == "verify")
            fields = d.inputSchema["properties"]
            assert "energyplus" not in fields and "blender" not in fields
            assert fields["book"]["default"] is False
            assert set(fields["draw_from"]["anyOf"][0]["enum"]) == set(ENGINEERING_TARGETS)
            data = dict(
                candidate="run/C1",
                model="building.json",
                config="config.json",
                epw="weather.epw",
                targets=["ifc"],
                book=True,
                **{folder: "delivery"},
            )
            with pytest.raises(ValueError, match="Unknown tool argument"):
                await server.call_tool(name, dict(data, energyplus="alternate"))
            for bad in (dict(model="../other"), dict(draw_from="gbxml")):
                with pytest.raises(ToolError):
                    await server.call_tool(name, dict(data, **bad))
            await server.call_tool(name, data)
            route, paths, kwargs = calls[-1]
            assert route == "bsa.dwelling_delivery." + op and kwargs["energyplus"] == exe
            assert paths == (area / "run" / "C1", area / "delivery")
            assert kwargs["book"] is True
        assert len(calls) == 2

    asyncio.run(check())


@pytest.mark.skipif(
    not (os.getenv("BSA_TEST_ROOM_AIR_DATA") and os.getenv("BSA_TEST_ENERGYPLUS")),
    reason="Local Zurich EPW and EnergyPlus 25.2 required",
)
@pytest.mark.parametrize("book", (False, True))
def test_real_cli_and_worker_replay_on_two_room_negative_control(area, book):
    mcp = pytest.importorskip("mcp")
    pytest.importorskip("ifcopenshell")
    from mcp.client.stdio import stdio_client

    exe = Path(os.environ["BSA_TEST_ENERGYPLUS"])
    weather = Path(os.environ["BSA_TEST_ROOM_AIR_DATA"]) / "Zurich.epw"
    for p in (MODEL, CONFIG, weather):
        shutil.copyfile(p, area / p.name)
    solver = build(load_json(CONFIG), model=area / MODEL.name, epw=area / weather.name, energyplus=exe)
    result = solver.evaluate(solver.baseline, area / "C1")
    assert len(result["failures"]) == 2
    targets = ["ifc", "dxf", "gbxml"]
    command = [
        sys.executable,
        "-B",
        "-m",
        "bsa.cli",
        "readback",
        "dwelling",
        "C1",
        "--config",
        CONFIG.name,
        "--model",
        MODEL.name,
        "--epw",
        weather.name,
        "--energyplus",
        str(exe),
        "--to",
        *targets,
        *(["--book"] if book else []),
        "--out",
        "issued",
    ]
    proc = subprocess.run(command, cwd=area, capture_output=True, text=True, timeout=240)
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert not data["replayed"] and data["failures"] == result["failures"]
    assert data["floor_pages"] == 4 and data["drawing_review"] == []
    assert data["floors"][0]["targets"]["gbxml"]["omitted"] == dict(elements=10, ports=16, architecture=17)
    root = (area / "issued").rename(area / "moved")
    assert data["inventory_sha256"] == file_hash(root / "evidence.json")
    assert data["installation"]["status"] == "hold"
    assert data["installation"]["height_failures"] == ["Z001", "Z002"]
    report = load_json(root / "installation.json")
    assert report["summary"] == data["installation"]
    assert not report["summary"]["decision_disagreements"]
    from pypdf import PdfReader

    pdf = PdfReader(root / "floor-01/drawings/drawings.pdf")
    assert all("MOUNTING HEIGHT" in p.extract_text() for p in pdf.pages)
    assert ("book" in data) == book
    if book:
        import csv

        book_summary = data["book"]
        assert book_summary["pages"] == 8 and book_summary["sections"] == 2 and book_summary["links"] == 18
        proof = PdfReader(root / book_summary["file"])
        assert len(proof.pages) == 8 and len(proof.outline) == 8
        assert all("MOUNTING HEIGHT" in p.extract_text() for p in proof.pages)
        assert "FAIL" in proof.pages[0].extract_text()
        assert "2.85" in proof.pages[1].extract_text()
        assert sum(len(p.annotations or ()) for p in proof.pages) == 18
        with (root / book_summary["rooms_csv"]).open(encoding="utf-8-sig", newline="") as stream:
            rooms = list(csv.DictReader(stream))
        assert [row["section_pdf_page"] for row in rooms] == ["7", "8"]
        assert sum(int(r["outside_or_unavailable_h"]) for r in rooms) == 1392
        for row in rooms:
            assert float(row["upper_base_margin_mm"]) == -120
            assert "below_minimum_unit_height" in row["selected_holds"]
            section = proof.pages[int(row["section_pdf_page"]) - 1].extract_text()
            assert row["section_drawing"] in section and row["unit"] in section
        with pytest.raises(ValueError, match="book option"):
            dwelling_delivery.verify(
                area / "C1",
                root,
                model=area / MODEL.name,
                config=area / CONFIG.name,
                epw=area / weather.name,
                energyplus=exe,
                targets=targets,
            )

    async def check():
        params = mcp.StdioServerParameters(
            command=sys.executable,
            args=["-B", "-m", "bsa.mcp_server", "--energyplus", str(exe)],
            cwd=str(ROOT),
            env=dict(os.environ),
        )
        async with stdio_client(params) as streams, mcp.ClientSession(*streams) as session:
            await session.initialize()
            response = await session.call_tool(
                "bsa_verify_dwelling_model",
                dict(
                    candidate="C1",
                    run_dir="moved",
                    config=CONFIG.name,
                    model=MODEL.name,
                    epw=weather.name,
                    targets=targets,
                    book=book,
                ),
            )
            assert not response.isError, response.content
            assert response.structuredContent == dict(data, replayed=True)

    asyncio.run(check())
    entry = "floor-01/circuits-ifc.json"
    path = root / entry
    changed = load_json(path)
    changed["circuits"][0]["return_air"]["length_m"] *= 1.2
    path.write_text(json.dumps(changed))
    seal = load_json(root / "evidence.json")
    seal["files"][entry] = file_hash(path)
    (root / "evidence.json").write_text(json.dumps(seal))
    with pytest.raises(ValueError, match="circuits-ifc.json"):
        dwelling_delivery.verify(
            area / "C1",
            root,
            model=area / MODEL.name,
            config=area / CONFIG.name,
            epw=area / weather.name,
            energyplus=exe,
            targets=targets,
            book=book,
        )
