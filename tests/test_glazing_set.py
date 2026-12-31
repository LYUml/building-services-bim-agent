"""Audit native dimensions, sheet navigation, measured air plans and immutable replay."""

import csv
import json

import pytest
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash

from bsa import glazing_review, plan_review, workspace

ezdxf = pytest.importorskip("ezdxf")
pypdf = pytest.importorskip("pypdf")
EXAMPLES = workspace.ROOT / "examples/model-readback"
BASE = EXAMPLES / "glazed-office.json"
FRAME = "office-local"


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    return tmp_path


def _rows(root, name):
    with (root / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _destinations(pdf, page):
    references = {p.indirect_reference.idnum: i for i, p in enumerate(pdf.pages)}
    return [references[a.get_object()["/Dest"][0].idnum] for a in pdf.pages[page].annotations or ()]


def test_native_sheet_dimensions_navigation_and_no_invented_north(project):
    root = project / "window"
    report = glazing_review.run(BASE, root, frame=FRAME)
    assert report["study"] is report["north_clockwise_deg"] is None
    assert not report["construction_issue"] and not report["design_accepted"]
    assert report["sheet_set"]["dimensions"] == 18
    assert report["sheet_set"]["dxf_net_glass_m2"] == pytest.approx(3.84)
    measured = report["sheet_set"]["sheets"][1]["drawing"]["geometry"]["panes"]
    assert len(measured) == 1 and measured[0]["max_corner_error_m"] < 1e-8
    assert len(report["artifacts"]) == 16
    assert report["sheet_set"]["links"] == 8
    pdf = pypdf.PdfReader(root / "drawings.pdf")
    assert len(pdf.pages) == 3
    assert sorted(_destinations(pdf, 0)) == [1, 1, 1, 2, 2, 2]
    assert _destinations(pdf, 2) == [0]
    assert "NOT FOR CONSTRUCTION" in pdf.pages[0].extract_text()
    assert not any(e.get("text") == "N" for e in load_json(root / "sheet-01.json")["entities"])
    native = ezdxf.readfile(root / "sheet-02.dxf")
    measures = sorted(d.get_measurement() for d in native.modelspace().query("DIMENSION"))
    assert measures == pytest.approx([700, 1100, 1200, 1600, 2200, 2200, 3000, 6000])
    assert len(native.modelspace().query('LWPOLYLINE[layer=="A-GLAZ"]')) == 1
    panes = _rows(root, "glazing.csv")
    assert [p["uid"] for p in panes] == ["W-East", "W-West"]
    assert float(panes[0]["bottom_left_y_m"]) == pytest.approx(2.2)
    assert float(panes[1]["bottom_left_y_m"]) == pytest.approx(3.8)
    dates = {f: f.stat().st_mtime_ns for f in root.iterdir()}
    assert glazing_review.verify(BASE, root, frame=FRAME) == dict(report, replayed=True)
    assert all(f.stat().st_mtime_ns == t for f, t in dates.items())
    with pytest.raises(ValueError, match="fresh"):
        glazing_review.run(BASE, root, frame=FRAME)


def test_long_elevation_split_links_and_inert_ids(project):
    source = project / "stacked.json"
    doc = load_json(BASE)
    doc["glazing"] = [
        dict(doc["glazing"][0], uid=f"=W{i}", width_m=0.7, height_m=0.85, sill_center_m=[8, i + 0.5, 0.2])
        for i in range(6)
    ]
    doc["glazing"].append(dict(doc["glazing"][0], uid="upper", sill_center_m=[8, 0.5, 1.65]))
    dump_json(source, doc)
    root = project / "set"
    out = glazing_review.run(source, root, frame=FRAME)
    assert out["panes"] == 7 and out["sheet_set"]["pages"] == 3
    assert out["net_glass_m2"] == pytest.approx(7 * 0.7 * 0.85)
    pdf = pypdf.PdfReader(root / "drawings.pdf")
    assert "G-E01-2" in pdf.pages[2].extract_text()
    assert 2 in _destinations(pdf, 0)
    assert set(_destinations(pdf, 1)) == {0, 2} and set(_destinations(pdf, 2)) == {0, 1}
    rows = _rows(root, "glazing.csv")
    assert [row["sheet"] for row in rows] == ["G-E01"] * 4 + ["G-E01-2"] * 3
    assert rows[0]["uid"] == "'=W0"
    assert rows[1]["uid"] == "upper"
    assert load_json(root / "schedule.json")["rooms"][0]["walls"][0]["panes"][0]["uid"] == "=W0"
    assert glazing_review.verify(source, root, frame=FRAME)["replayed"]


def test_total_saved_glass_area_is_checked_before_binding(project, monkeypatch):
    from bsa import plan_files
    from bsa.glazing_sheets import audit

    inspect = audit.inspect

    def wrong_area(view, document):
        check = inspect(view, document)
        return dict(check, net_m2=check["net_m2"] + 0.01)

    monkeypatch.setattr(audit, "inspect", wrong_area)
    monkeypatch.setattr(plan_files, "bind", lambda *a, **kw: pytest.fail("Bound inconsistent elevations"))
    with pytest.raises(ValueError, match="Total net glass"):
        glazing_review.run(BASE, project / "wrong-area", frame=FRAME)


def test_reject_resealed_changed_files_and_unrelated_source(project):
    root = project / "saved"
    glazing_review.run(BASE, root, frame=FRAME)
    report = root / "report.json"
    original = report.read_bytes()
    for name in ("drawings.pdf", "sheet-01.pdf", "sheet-02.dxf", "glazing.csv", "schedule.json"):
        path = root / name
        saved = path.read_bytes()
        if name.endswith("dxf"):
            drawing = ezdxf.readfile(path)
            drawing.modelspace().query("DIMENSION").first.dxf.text = "WRONG"
            drawing.saveas(path)
        elif name.endswith("json"):
            path.write_text("{}", encoding="utf8")
        else:
            path.write_bytes(saved + b"\nchanged")
        doc = load_json(report)
        doc["files"][name] = file_hash(path)
        report.write_text(json.dumps(doc), encoding="utf8")
        with pytest.raises(ValueError):
            glazing_review.verify(BASE, root, frame=FRAME)
        path.write_bytes(saved)
        report.write_bytes(original)
    shifted = load_json(BASE)
    shifted["glazing"][0]["sill_center_m"][1] += 0.125
    copy = project / "shift.json"
    dump_json(copy, shifted)
    with pytest.raises(ValueError, match="observation"):
        glazing_review.verify(copy, root, frame=FRAME)


def test_mixed_service_model_includes_glass_in_plan_and_checks(project):
    doc = load_json(EXAMPLES / "model.json")
    doc["glazing"] = load_json(BASE)["glazing"]
    source = project / "mixed.json"
    dump_json(source, doc)
    root = project / "air"
    opt = dict(frame=FRAME, adapter="exchange", brief=EXAMPLES / "duties.json", details=True)
    result = plan_review.run(source, root, **opt)
    assert result["air"] == "pass" and result["notes"] == 0
    assert plan_review.verify(source, root, **opt)["replayed"]
    assert set(load_json(root / "schedule.json")["net_glazing"]["room-a"]) == {"W-East", "W-West"}
    document = ezdxf.readfile(root / "plan.dxf")
    assert len(document.modelspace().query('LINE[layer=="A-NET-GLASS"]')) == 9
    assert "ALL HEIGHTS" in pypdf.PdfReader(root / "plan.pdf").pages[0].extract_text()


def test_fails_closed_before_creating_folder(project):
    out = project / "unknown"
    for kwargs in (dict(study=project), dict(scenario=BASE), dict(annual=True), dict(epw=BASE)):
        with pytest.raises(ValueError, match="both"):
            glazing_review.run(BASE, out, frame=FRAME, **kwargs)
    with pytest.raises(ValueError, match="no measured"):
        glazing_review.run(EXAMPLES / "model.json", out, frame=FRAME)
    register = project / "wrong.json"
    dump_json(register, dict(load_json(EXAMPLES / "glazing-sheet.json"), north_clockwise_deg=90))
    with pytest.raises(ValueError, match="north"):
        glazing_review.run(BASE, out, frame=FRAME, sheet=register, study=project, scenario=BASE)
    with pytest.raises(ValueError, match="register"):
        glazing_review.run(BASE, out, frame="wrong", sheet=register)
    assert not out.exists()
