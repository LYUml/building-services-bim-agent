"""Measure the PDF and inspect editable CAD geometry against independent source data."""

from itertools import combinations

import ezdxf
import pytest
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

from bsa import plan_review, workspace

pytest.importorskip("shapely")
pytest.importorskip("reportlab")
pypdf = pytest.importorskip("pypdf")

ROOT = workspace.ROOT / "examples/model-readback"
MODEL = ROOT / "model.json"
OPTIONS = dict(adapter="exchange", frame="office-local", brief=ROOT / "duties.json")


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    return tmp_path / "plan"


def test_editable_dimensions_schedule_and_printed_scale(project):
    from shapely.geometry import Point, box

    result = plan_review.run(MODEL, project, **OPTIONS)
    assert not result["design_accepted"] and result["air"] == "pass" and result["notes"] == 0
    assert plan_review.verify(MODEL, project, **OPTIONS)["replayed"]
    native = ezdxf.readfile(project / "plan.dxf")
    msp = native.modelspace()
    assert sorted(round(d.get_measurement()) for d in msp.query("DIMENSION")) == [6000, 8000]
    assert all(e.has_xdata("BSA_DRAWING") for e in msp)
    assert len({e.get_xdata("BSA_DRAWING")[0].value for e in msp}) == len(msp)
    assert result["pdf"]["paper_mm"] == pytest.approx([420, 297], abs=0.001)
    assert result["pdf"]["reference_measured_mm"] == pytest.approx(50, abs=0.001)
    text = pypdf.PdfReader(project / "plan.pdf").pages[0].extract_text()
    assert all(
        name in text for name in ["SA-01", "SA-02", "AHU-A", "D300", "D200", "BRANCH AIR BALANCE", "100"]
    )
    assert all(name in text for name in ["DRAWING NO.", "CHECKED BY", "APPROVED BY", "NOT FOR CONSTRUCTION"])
    assert not result["construction_issue"]
    viewport = result["drawing"]["paper_space"]
    assert viewport["locked"] and viewport["window_error_mm"] < 1e-6
    assert viewport["paper_mm"] == [420, 297] and viewport["scale_denominator"] == 40
    assert not viewport["native_plot_verified"]
    assert native.header["$TILEMODE"] == 0 and native.active_layout().name == viewport["layout"]
    assert native.layers.get("M-SAD").dxf.lineweight == 35
    assert result["pdf"]["text"]["reserved_labels"] == result["labels_placed"]
    assert result["pdf"]["text"]["position_or_height_error_mm"] < 0.001
    schedule = load_json(project / "schedule.json")
    assert [e["target_l_s"] for e in schedule["terminals"]] == [45, 55]
    spec = load_json(project / "plan.json")
    targets = [e for e in spec["entities"] if e["classification"] == "design_target"]
    assert [e["text"] for e in targets] == ["45", "55", "100"]
    assert {e["source"] for e in targets} == {file_hash(OPTIONS["brief"])} == {schedule["brief_sha256"]}
    assert schedule["observation_sha256"] == file_hash(project / "inspection/observation.json")
    assert any(e.get("text") == "45" and e["classification"] == "given" for e in spec["entities"])
    boxes = [box(*row["bounds_mm"]) for row in schedule["labels"]]
    assert all(not a.intersects(b) for a, b in combinations(boxes, 2))
    assert all(not b.contains(Point(158, 149)) for b in boxes)


@pytest.mark.parametrize(
    "file",
    ["plan.dxf", "plan.pdf", "schedule.json", "plan.json", "plan-report.json", "inspection/quality.json"],
)
def test_changed_artifacts_fail_independent_replay(project, file):
    plan_review.run(MODEL, project, **OPTIONS)
    path = project / file
    if file.endswith("dxf"):
        doc = ezdxf.readfile(path)
        next(e for e in doc.modelspace().query("TEXT") if e.dxf.text == "SA-01").dxf.text = "Changed"
        doc.saveas(path)
    elif file.endswith("pdf"):
        path.write_bytes(path.read_bytes() + b"\n")
    else:
        path.write_text("{}")
    with pytest.raises(ValueError):
        plan_review.verify(MODEL, project, **OPTIONS)


def test_failed_duties_are_printed_and_model_is_immutable(project):
    brief = load_json(OPTIONS["brief"])
    brief["branches"][0]["terminal_duties_l_s"] = {"SA-01": 55, "SA-02": 45}
    schedule = project.parent / "scheduled.json"
    dump_json(schedule, brief)
    result = plan_review.run(MODEL, project, **dict(OPTIONS, brief=schedule))
    assert result["air"] == "fail"
    text = pypdf.PdfReader(project / "plan.pdf").pages[0].extract_text()
    assert text.count("FAIL") >= 3
    actual = load_json(project / "schedule.json")["terminals"]
    assert [e["flow_l_s"] for e in actual] == [45, 55]
    assert all(t["status"] == "fail" for t in actual)
    with pytest.raises(ValueError, match="fresh"):
        plan_review.run(MODEL, project, **OPTIONS)


def test_limits_and_missing_geometry_are_explicit(project):
    data = load_json(MODEL)
    terminal = next(e for e in data["elements"] if e.get("mark") == "SA-01")
    terminal.pop("origin_m")
    terminal["mark"] = "T" * 100
    path = project.parent / "input.json"
    dump_json(path, data)
    result = plan_review.run(path, project, adapter="exchange", frame="office-local")
    assert result["air"] == "not_requested"
    notes = {r["reason"] for r in load_json(project / "schedule.json")["issues"]}
    assert {"full_mark_in_schedule_only", "missing_symbol_location"} <= notes
    data["spaces"].append(dict(data["spaces"][0], uid="upper", loops_m=[[[0, 0, 3], [6, 0, 3], [6, 8, 3]]]))
    path = project.parent / "multi.json"
    dump_json(path, data)
    with pytest.raises(ValueError, match="single storey"):
        plan_review.run(path, project.parent / "other", adapter="exchange", frame="office-local")


def test_overflow_and_escaped_cad_text_remain_indexed(project):
    data = load_json(MODEL)
    data["spaces"][0]["number"] = "%%dUP"
    data["elements"] += [dict(uid=f"extra{i}", role="terminal", mark=f"T{i}", ports=[]) for i in range(15)]
    data["elements"][-1]["mark"] = r"\U+0032"
    data["elements"][-2]["mark"] = "%%c"
    path = project.parent / "large.json"
    dump_json(path, data)
    result = plan_review.run(path, project, **OPTIONS)
    index = load_json(project / "schedule.json")
    issues = [row["reason"] for row in index["issues"]]
    assert result["notes"] == len(issues)
    assert issues.count("terminal_in_index_only") == 2
    assert "full_mark_in_schedule_only" in issues and "room_label_in_schedule_only" in issues
    assert "branch_table_in_inspection_only" not in issues
    assert set(t["mark"] for t in index["terminals"]) >= {r"\U+0032", "%%c"}
    text = pypdf.PdfReader(project / "plan.pdf").pages[0].extract_text()
    assert "%%" not in text and "SEE INDEX" in text
    assert plan_review.verify(path, project, **OPTIONS)["replayed"]


def test_project_register_and_observed_sheet_identity(project):
    import jsonschema

    register = project.parent / "register.json"
    data = load_json(ROOT / "sheet.json")
    data.update(
        drawing_no="MH-021",
        project_no="SAMPLE",
        date="2026-01-13",
        revision="A",
        change="TEST ONLY",
        north_clockwise_deg=23,
        north_basis="Test orientation",
    )
    jsonschema.validate(data, load_json(workspace.ROOT / "contracts/plan-sheet-v1.json"))
    dump_json(register, data)
    options = dict(OPTIONS, sheet=register)
    result = plan_review.run(MODEL, project, **options)
    assert result["drawing_no"] == "MH-021" and result["sheet_sha256"] == file_hash(register)
    assert plan_review.verify(MODEL, project, **options)["replayed"]
    spec = load_json(project / "plan.json")
    labels = [
        e["text"] for e in spec["entities"] if e["kind"] == "text" and e["source"] == file_hash(register)
    ]
    assert {"MH-021", "SAMPLE", "N", "TEST ONLY", "2026-01-13", "A"} <= set(labels)
    register.write_text(register.read_text().replace("MH-021", "MH-022"))
    with pytest.raises(ValueError, match="replay differs"):
        plan_review.verify(MODEL, project, **options)


@pytest.mark.parametrize(
    "edit",
    [
        dict(approved_by="A"),
        dict(frame="other"),
        dict(revision="A"),
        dict(date="2026-02-29"),
        dict(north_clockwise_deg=0),
        dict(drawing_no="%%c"),
        dict(north_basis="unspecified"),
    ],
)
def test_register_needs_evidence_and_cannot_approve(project, edit):
    register = project.parent / "register.json"
    dump_json(register, load_json(ROOT / "sheet.json") | edit)
    with pytest.raises(ValueError):
        plan_review.run(MODEL, project, sheet=register, **OPTIONS)
    assert not project.exists()


def test_text_and_viewport_inspections_are_independent(project):
    from bsa.cad_sheet import pdf_lines
    from bsa.sheet_templates.cad import inspect
    from bsa.sheet_templates.proof import inspect_text

    plan_review.run(MODEL, project, **OPTIONS)
    spec = load_json(project / "plan.json")
    native = ezdxf.readfile(project / "plan.dxf")
    next(v for v in native.active_layout().viewports() if v.dxf.id != 1).dxf.view_height *= 0.9
    with pytest.raises(ValueError, match="viewport"):
        inspect(native, spec["sheet"])
    placements = load_json(project / "schedule.json")["labels"]
    pdf = project / "plan.pdf"
    _, geometry = pdf_lines(pdf)
    page = pypdf.PdfReader(pdf).pages[0]
    x, y, xx, yy = placements[0]["bounds_mm"]
    with pytest.raises(ValueError, match="Line through printed text"):
        inspect_text(page, spec, [*geometry, ((x, (y + yy) / 2), (xx, (y + yy) / 2))], placements)
    placements[0]["bounds_mm"] = [0, 0, 5, 5]
    with pytest.raises(ValueError, match="reserved area"):
        inspect_text(page, spec, geometry, placements)


def test_disconnected_ports_are_visible_on_plan(project):
    data = load_json(MODEL)
    for item in data["elements"]:
        if item["uid"] in ("unit", "trunk"):
            item["ports"][0].update(connected=False, peers=[])
    path = project.parent / "broken.json"
    dump_json(path, data)
    result = plan_review.run(path, project, **OPTIONS)
    assert result["air_checks"]["connectivity"] == "fail"
    rows = load_json(project / "schedule.json")["interfaces"]
    assert {r["uid"] for r in rows if r["status"] == "open"} == {"unit", "trunk"}
    assert any(
        e["layer"] == "M-OPEN" and e["source"] in ("unit", "trunk")
        for e in load_json(project / "plan.json")["entities"]
    )
