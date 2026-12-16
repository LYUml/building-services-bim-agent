"""Exercise the exact catalogue audit that gates Setup.cmd before native work."""

import asyncio
from pathlib import Path
import runpy

import pytest


def test_setup_catalogue_covers_only_reachable_operations():
    pytest.importorskip("mcp")
    from bsa.mcp_worker import OPERATIONS

    script = Path(__file__).resolve().parents[1] / "scripts" / "check_mcp_contract.py"
    receipt = asyncio.run(runpy.run_path(str(script))["audit"]())
    tools = {v["name"]: v["worker_operations"] for v in receipt["tools"]}
    assert tools["bsa_deliver_hvac"] == ["bsa.plant.routed_delivery.run"]
    resources = receipt["resource_worker_operations"]
    assert resources["reference"] == ["bsa.reference_library.read"]
    routes = [*tools.values(), *resources.values()]
    assert {op for names in routes for op in names} == OPERATIONS
    assert receipt["unknown_fields_rejected"] and receipt["exact_route_coverage"]
    assert receipt["host_runtime_fields_excluded"] and not receipt["design_accepted"]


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
