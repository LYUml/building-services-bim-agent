"""Exercise the regular optimization API, reopening the IFC and rechecking the ledger."""

import asyncio
import csv
import json
import shutil

import pytest

from bsa import work_area, workspace
from bsa import design_search_workflow as study
from bsa.optimization import decision
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash
from bsa.system_design import evidence

EXAMPLES = workspace.ROOT / "examples"


@pytest.fixture
def host(monkeypatch):
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


def _short(host):
    pytest.importorskip("ifcopenshell")
    p = load_json(EXAMPLES / "optimization/office-distribution.json")
    p["routing"].update(paths_per_exit=1, layouts_per_assignment=1)
    x = p["distribution"]
    for field, key in [("fans", "basic"), ("controls", "hold"), ("sizing", "medium")]:
        x[field] = {key: x[field][key]}
    dump_json(host / "problem.json", p)
    shutil.copyfile(EXAMPLES / "routing-site/office.ifc", host / "office.ifc")
    return p


def test_cross_workers_native_replay_and_tamper(host):
    _short(host)
    path, out = host / "problem.json", host / "run"
    args = dict(model=host / "office.ifc")
    run = study.run(path, out, workers=2, **args)
    saved = load_json(out / "manifest.json")
    replay = study.verify(path, out, **args)
    assert replay["selection"] == run["selection"]
    for name, value in decision.reselect(out)["selection"].items():
        assert value == run["selection"][name]
    assert replay["front_scope"] == "generated_candidates_only"
    assert replay["search_complete"] and not replay["design_accepted"]
    assert not replay["distribution"]["route_generation_complete"]
    assert replay["recalculated_count"] == run["evaluated_count"] > 1
    assert load_json(out / "manifest.json") == saved
    folder = out / run["selected_id"]
    metrics = run["selection"]["metrics"]
    check = load_json(folder / "readback.json")
    assert check["air"]["status"] == "pass"
    assert not check["proposed_wall_openings_cut"]
    with (folder / "ducts.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert sum(float(r["length_m"]) for r in rows) == pytest.approx(metrics["duct_length_m"])
    with (folder / "cashflows.csv").open(encoding="utf-8-sig", newline="") as stream:
        assert len(list(csv.DictReader(stream))) == 4 * 21

    # First catch a changed document by digest, then by fresh engineering replay.
    changed = folder / "quantities.csv"
    with changed.open("a") as stream:
        stream.write("extra\n")
    with pytest.raises(ValueError, match="artifacts"):
        study.verify(path, out, **args)
    saved["artifacts"][changed.relative_to(out).as_posix()] = file_hash(changed)
    (out / "manifest.json").write_text(json.dumps(saved), encoding="utf8")
    with pytest.raises(ValueError, match="quantities.csv"):
        study.verify(path, out, **args)


def test_no_supplies_reach_all_rooms_preserves_diagnostic(host):
    p = _short(host)
    p["routing"].update(max_sources=1, max_rooms_per_source=2)
    path, out = host / "blocked.json", host / "empty"
    dump_json(path, p)
    report = study.run(path, out, model=host / "office.ifc")
    assert report["selected_id"] is report["baseline_id"] is None
    assert report["evaluated_count"] == report["distribution"]["layout_count"] == 0
    assert report["stop"] == "no_generated_layout"
    assert not any(x.is_dir() for x in out.glob("C*"))
    assert study.verify(path, out, model=host / "office.ifc") == report


def test_mcp_worker_and_reselection(host):
    pytest.importorskip("mcp")
    from bsa.mcp_server import create_server

    _short(host)

    async def invoke():
        server = create_server()
        params = dict(problem="problem.json", model="office.ifc")
        _, a = await server.call_tool("bsa_optimize_design", params | dict(out="study"))
        _, b = await server.call_tool("bsa_verify_optimization", params | dict(run_dir="study"))
        _, c = await server.call_tool("bsa_reselect_design", dict(run_dir="study"))
        assert a["selection"] == b["selection"]
        for name, value in c["selection"].items():
            assert value == a["selection"][name]
        assert a["selection"]["feasible"]
        assert a["distribution"]["issued"] == b["distribution"]["issued"]

    asyncio.run(invoke())


def test_escaped_quantities_and_strict_table_shape(host):
    path = host / "output.csv"
    evidence.table(path, [dict(name="  =formula", cost=-2), dict(name="@id", cost=0)], False)
    assert path.read_text(encoding="utf-8-sig").splitlines() == ["name,cost", "'  =formula,-2", "'@id,0"]
    with pytest.raises(ValueError, match="Inconsistent"):
        evidence.table(host / "bad.csv", [dict(name="X"), dict(other="X")], False)

@pytest.mark.parametrize("access", [False, True])
def test_distribution_viewer_pinned_per_execution(host, monkeypatch, access):
    from bsa.system_design import report, workflow

    p = _short(host)
    p["routing"].update(max_sources=1, max_rooms_per_source=2)
    path, out = host / "blocked.json", host / "empty"
    dump_json(path, p)
    assets = ("viewer.html", "theme.css", "plan.js", "app.js", "access.js")
    original = report._ROOT
    monkeypatch.setattr(report, "_ROOT", host)
    coverage = workflow._coverage

    def during_run(*args):
        for name in assets:
            (host / name).write_text("changed", encoding="utf8")
        data = coverage(*args)
        if access:
            data["coordination"] = {"service_access": {"assessed": True}}
        data["note"] = "供风</script>"
        return data

    monkeypatch.setattr(workflow, "_coverage", during_run)
    for action in (study.run, study.verify):
        for name in assets:
            shutil.copyfile(original / name, host / name)
        action(path, out, model=host / "office.ifc")
        html = (out / "report.html").read_text(encoding="utf8")
        assert "/* access extension */" not in html
        assert r"\u4f9b\u98ce\u003c/script>" in html
        assert ((original / "access.js").read_text(encoding="utf8") in html) == access
    with pytest.raises(ValueError, match="exactly one .* in viewer.html"):
        report.snapshot()
    for name in assets:
        shutil.copyfile(original / name, host / name)
    (host / "app.js").write_text("missing slot", encoding="utf8")
    with pytest.raises(ValueError, match="exactly one .* in app.js"):
        report.snapshot()
