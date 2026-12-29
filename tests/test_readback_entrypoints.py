"""Smoke the public adapters through the actual CLI and typed MCP worker."""

import asyncio
import importlib.util
import json
import os
import shutil
import subprocess
import sys

import pytest
from bsa.model_adapters import ADAPTERS

from bsa import workspace


@pytest.fixture
def project(tmp_path, monkeypatch):
    for name in (
        "model.json",
        "duties.json",
        "sheet.json",
        "floor-context.json",
        "moosas-study.json",
        "glazed-office.json",
        "glazing-sheet.json",
    ):
        shutil.copyfile(workspace.ROOT / "examples/model-readback" / name, tmp_path / name)
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    return tmp_path


def test_cli_inspect_verify(project):
    base = [sys.executable, "-B", "-m", "bsa.cli", "readback"]
    options = ["--adapter", "exchange", "--frame", "office-local", "--brief", "duties.json"]
    if importlib.util.find_spec("shapely"):
        options += ["--context", "floor-context.json"]
    for action in (["inspect", "model.json", "--out", "review"], ["verify", "model.json", "review"]):
        completed = subprocess.run(
            base + action + options, cwd=project, text=True, capture_output=True, timeout=90
        )
        assert completed.returncode == 0, completed.stderr
        summary = json.loads(completed.stdout)
        assert summary["replayed"] == (action[0] == "verify") and summary["air"] == "pass"
        assert summary["conversion"] is None and not summary["design_accepted"]
        if "--context" in options:
            assert summary["floor"]["alignment"] == {"aligned": 2}


def test_cli_draw_and_verify_read_only(project):
    pytest.importorskip("shapely")
    pytest.importorskip("reportlab")
    pytest.importorskip("pypdf")
    args = [
        sys.executable,
        "-B",
        "-m",
        "bsa.cli",
        "readback",
        "glazing",
        "glazed-office.json",
        "--frame",
        "office-local",
        "--sheet",
        "glazing-sheet.json",
    ]
    for action in ("--out", "--verify"):
        p = subprocess.run(args + [action, "window"], cwd=project, text=True, capture_output=True, timeout=90)
        assert p.returncode == 0, p.stderr
        report = json.loads(p.stdout)
        assert report["sheet_set"]["dxf_net_glass_m2"] == pytest.approx(3.84)
        assert report["replayed"] == (action == "--verify")
        assert report["study"] is None


async def _glazing_tools(session, definitions):
    parameters = dict(source="glazed-office.json", sheet="glazing-sheet.json", frame="office-local")
    for name, folder in (("bsa_create_glazing_set", "out"), ("bsa_verify_glazing_set", "run_dir")):
        assert set(definitions[name].inputSchema["properties"]) == {
            "source",
            "frame",
            "sheet",
            "study",
            "scenario",
            "epw",
            "annual",
            folder,
        }
        options = {**parameters, folder: "window"}
        for invalid in ({"scenario": "../outside"}, {"epw": "../weather.epw"}, {"blender": "model.json"}):
            rejected = await session.call_tool(name, options | invalid)
            assert rejected.isError
        result = await session.call_tool(name, options)
        assert not result.isError, result.content
        report = result.structuredContent
        assert report["sheet_set"]["pages"] == 3 and report["study"] is None
        assert not report["design_accepted"] and report["replayed"] == (folder == "run_dir")


def test_live_mcp_worker(project):
    sdk = pytest.importorskip("mcp")
    from mcp.client.stdio import stdio_client

    async def check():
        params = sdk.StdioServerParameters(
            command=sys.executable,
            args=["-B", "-m", "bsa.mcp_server"],
            cwd=str(workspace.ROOT),
            env=dict(os.environ),
        )
        async with stdio_client(params) as streams, sdk.ClientSession(*streams) as session:
            await session.initialize()
            definitions = {t.name: t for t in (await session.list_tools()).tools}
            assert "bsa_moosas_status" in definitions and "bsa_moosas_install" not in definitions
            probe = await session.call_tool("bsa_moosas_status", {})
            assert not probe.isError and type(probe.structuredContent["ready"]) is bool
            assert type(probe.structuredContent["annual_engine"]["ready"]) is bool
            annual = os.getenv("BSA_TEST_MOOSAS_UBUNTU") == "1"
            study_tools = ("bsa_run_moosas_study", "bsa_verify_moosas_study")
            for name in study_tools:
                assert set(definitions[name].inputSchema["properties"]) == {
                    "source",
                    "scenario",
                    "frame",
                    "epw",
                    "annual",
                    "out" if name == study_tools[0] else "run_dir",
                }
            if os.getenv("BSA_TEST_MOOSAS_RUNTIME") == "1":
                for name, options in zip(study_tools, (dict(out="sim"), dict(run_dir="sim"))):
                    response = await session.call_tool(
                        name,
                        dict(
                            source="model.json",
                            scenario="moosas-study.json",
                            frame="office-local",
                            annual=annual,
                            **options,
                        ),
                    )
                    assert not response.isError, response.content
                    data = response.structuredContent
                    assert data["metrics"]["hours"] == 8760 and not data["design_accepted"]
                    assert data["replayed"] == (name == study_tools[1])
                    assert ("energyplus" in data) == annual
                    if annual:
                        assert data["energyplus"]["hours"] == 8760
                        assert data["energyplus"]["completion_verified"]
            tool = "bsa_convert_model"
            properties = definitions[tool].inputSchema["properties"]
            assert set(properties["adapter"]["enum"]) == set(ADAPTERS)
            targets = properties["target"].get("enum") or [properties["target"]["const"]]
            assert set(targets) == {k for k, v in ADAPTERS.items() if v.write}
            catalog = await session.call_tool("bsa_model_formats", {})
            assert not catalog.isError and set(catalog.structuredContent["formats"]) == set(ADAPTERS)
            args = dict(source="model.json", adapter="exchange", brief="duties.json", frame="office-local")
            if importlib.util.find_spec("shapely"):
                args["context"] = "floor-context.json"
            for untrusted in (
                dict(blender="model.json"),
                dict(source="../model.json"),
                dict(context="../floor-context.json"),
                dict(adapter="other"),
            ):
                rejected = await session.call_tool(
                    tool, dict(args, target="exchange", out="rejected") | untrusted
                )
                assert rejected.isError
            assert not (project / "rejected").exists()
            operations = [
                ("bsa_read_model", dict(out="observed")),
                (tool, dict(out="converted", target="exchange")),
                ("bsa_verify_model_exchange", dict(run_dir="converted", target="exchange")),
                ("bsa_export_model_set", dict(out="multi", targets=["exchange", "dxf"])),
                ("bsa_verify_model_set", dict(run_dir="multi", targets=["dxf", "exchange"])),
            ]
            if all(importlib.util.find_spec(pkg) for pkg in ("shapely", "reportlab", "pypdf")):
                await _glazing_tools(session, definitions)
                operations.extend(
                    [
                        ("bsa_create_model_plan", dict(out="plan", sheet="sheet.json", details=True)),
                        ("bsa_verify_model_plan", dict(run_dir="plan", sheet="sheet.json", details=True)),
                    ]
                )
            for name, options in operations:
                response = await session.call_tool(name, dict(args, **options))
                assert not response.isError, response.content
                data = response.structuredContent
                assert data["air"] == "pass" and not data["design_accepted"]
                assert data["replayed"] == name.startswith("bsa_verify_")
                if "context" in args:
                    assert data["floor"]["alignment"] == {"aligned": 2}
                if name.endswith("_plan"):
                    assert data["sheet_set"]["pages"] == 3 and data["inlet_sections"]["computed"] == 3
                if name.endswith("_set"):
                    assert data["complete"] and data["targets"]["dxf"]["status"] == "preserved"
            (project / "converted" / "comparison.json").write_text("{}")
            failed = await session.call_tool(
                "bsa_verify_model_exchange", dict(args, run_dir="converted", target="exchange")
            )
            assert failed.isError

    asyncio.run(check())
