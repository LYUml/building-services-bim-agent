"""Exercise the exact catalogue audit that gates Setup.cmd before native work."""

import asyncio
from pathlib import Path
import runpy

import pytest


def test_setup_catalogue_covers_only_reachable_operations():
    pytest.importorskip("mcp")
    from bsa import mcp_tools
    from bsa.mcp_worker import OPERATIONS

    script = Path(__file__).resolve().parents[1] / "scripts" / "check_mcp_contract.py"
    receipt = asyncio.run(runpy.run_path(str(script))["audit"]())
    tools = {v["name"]: v["worker_operations"] for v in receipt["tools"]}
    assert tools["bsa_deliver_hvac"] == ["bsa.plant.routed_delivery.run"]
    assert tools["bsa_optimize_design"] == ["bsa.design_search_workflow.run"]
    assert tools["bsa_verify_optimization"] == ["bsa.design_search_workflow.verify"]
    assert tools["bsa_optimize_building"] == ["bsa.building_design_workflow.run"]
    assert tools["bsa_verify_building_optimization"] == ["bsa.building_design_workflow.verify"]
    resources = receipt["resource_worker_operations"]
    assert resources["reference"] == ["bsa.reference_library.read"]
    routes = [*tools.values(), *resources.values()]
    assert {op for names in routes for op in names} == OPERATIONS
    owners = receipt["declaration_modules"]
    assert set(owners) == set(tools) | set(resources)
    assert set(owners.values()) == {group.__name__ for group in mcp_tools.GROUPS}
    assert owners["bsa_read_source_plan"] == "bsa.mcp_tools.projects"
    assert owners["skill_reference"] == "bsa.mcp_tools.resources"
    assert all(Path(g.__file__).name in receipt["registration_sources"] for g in mcp_tools.GROUPS)
    assert receipt["unknown_fields_rejected"] and receipt["exact_route_coverage"]
    assert receipt["host_runtime_fields_excluded"] and not receipt["design_accepted"]


def test_setup_rejects_duplicate_and_dynamic_routes(tmp_path):
    pytest.importorskip("mcp")
    from types import SimpleNamespace
    from bsa.mcp_tools import projects

    script = Path(__file__).resolve().parents[1] / "scripts" / "check_mcp_contract.py"
    declarations = runpy.run_path(str(script))["declarations"]
    with pytest.raises(ValueError, match="Duplicate MCP declaration"):
        declarations([projects, projects])
    file = tmp_path / "untrusted.py"
    file.write_text("@server.tool()\ndef example(name):\n    return host.invoke(name)\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Literal worker operation required"):
        declarations([SimpleNamespace(__file__=file, __name__="example")])


def test_registration_keeps_workspace_and_runtimes_per_server(tmp_path, monkeypatch):
    pytest.importorskip("mcp")
    from mcp.server.fastmcp.exceptions import ToolError
    from bsa import mcp_server, worker_transport

    calls = []

    def collect(operation, args, kwargs, *, cwd):
        calls.append((operation, args, kwargs))
        return {"design_accepted": False}

    monkeypatch.setattr(worker_transport, "invoke", collect)

    async def check():
        old, new = tmp_path / "old", tmp_path / "new"
        old.mkdir()
        new.mkdir()
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(old))
        first = mcp_server.create_server(execute_options={"autocad": "first"})
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(new))
        second = mcp_server.create_server(execute_options={"autocad": "second"})
        args = {"project": "drawing.json", "out": "fresh"}
        with pytest.raises(ToolError, match="Host workspace changed"):
            await first.call_tool("bsa_draw_document", args)
        await second.call_tool("bsa_draw_document", args)
        assert calls == [
            (
                "bsa.drawing_access.run",
                (new.resolve() / "drawing.json", new.resolve() / "fresh"),
                {"autocad": "second", "graphviz": None},
            )
        ]

    asyncio.run(check())


def test_rendered_page_is_bound_to_the_returned_bytes(tmp_path):
    pytest.importorskip("mcp")
    import base64
    import hashlib
    from bsa.mcp_tools.pages import page_result

    image = tmp_path / "page.png"
    image.write_bytes(b"fixture")
    receipt = {"image_sha256": hashlib.sha256(b"fixture").hexdigest()}
    assert base64.b64decode(page_result(tmp_path, receipt).content[1].data) == b"fixture"
    image.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Rendered page changed"):
        page_result(tmp_path, receipt)


def test_existing_room_briefs_use_the_same_registered_entry(tmp_path, monkeypatch):
    from bsa import workspace
    from bsa.plant import routed_delivery

    brief = tmp_path / "brief.json"
    brief.write_text('{"system":"split"}')
    monkeypatch.setattr(workspace, "allowed", lambda p: p == brief.resolve())
    calls = []
    monkeypatch.setattr(
        routed_delivery.delivery,
        "run",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )
    options = dict(
        weather="station.epw",
        revit="host",
        runner="runner",
        autocad="console",
        work="work",
        siting_seed=None,
        revise_from="prior",
        previous_sha256="0" * 64,
    )
    routed_delivery.run("floor.ifc", brief, "out", **options)
    assert calls == [(("floor.ifc", brief.resolve(), "out"), options)]
