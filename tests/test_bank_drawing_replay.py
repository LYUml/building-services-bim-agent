"""Shared-air drawing replay on synthetic files. No Revit or AutoCAD acceptance."""

import json
from unittest.mock import patch

import pytest

from bsa import drawing_document as drawing
from bsa.plant import bank_response, bank_review, bank_sheet
from bsa.roomair import transmittal as tr
from test_drawing_plot import document, geometry, synthetic_plot


def test_issue_replay_and_prior_register_require_distinct_drawing_numbers(monkeypatch):
    from bsa.plant import bank_drain, bank_dx_sheet, bank_exhaust_sheet, bank_schematic

    for module, label in (
        (bank_drain, "M-502"), (bank_dx_sheet, "M-701"),
        (bank_schematic, "M-201"), (bank_exhaust_sheet, "M-301"),
    ):
        monkeypatch.setattr(module, "sheets", lambda live, key=label: {key: object()})
    assert list(bank_review.sheet_set({}, simulated=True, measured=True)) == [
        "M-101", "M-501", "M-502", "M-701", "M-601", "M-201", "M-301"
    ]
    assert list(bank_review.sheet_set({}, simulated=False, measured=False)) == [
        "M-101", "M-501", "M-502", "M-701", "M-301"
    ]
    monkeypatch.setattr(bank_exhaust_sheet, "sheets", lambda live: {"M-501": object()})
    with pytest.raises(ValueError, match="Duplicate shared drawing numbers: M-501"):
        bank_review.sheet_set({}, simulated=True, measured=True)


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))
    return tr.sha(path)


def sheet(root, name):
    doc = document()
    doc["sheet"]["number"] = name
    doc["layers"]["H-NOTE"] = dict(color=7, lineweight=18)
    note = geometry("label", "text", text="Room 1", insert=[20, 150], height=2.5, rotation=0)
    doc["entities"].append(dict(note, layer="H-NOTE"))
    spec = root / (name + ".json")
    write(spec, doc)
    out = root / name
    record = drawing.run(spec, out)
    record.update(synthetic_plot(out, doc))
    write(out / "drawing-result.json", record)
    row = dict(sheet=name, reopened=True, text_count=1, plot=record["plot"])
    return doc, row, record["dwg_sha256"]


@pytest.fixture
def issued(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    root = tmp_path / "issued"
    return root, *sheet(root, "M-101")


def test_replay_requires_every_drawing_file(issued):
    root, doc, row, digest = issued
    files = {}
    _, safe = bank_review.inside(root, evidence=files)
    assert bank_sheet.replay(root, safe, doc, row, digest) == 1
    assert bank_sheet.verify(doc, root / "M-101/reopened/source-export.dxf") == 1
    assert len(files) == 7
    for path in files:
        saved = path.read_bytes()
        path.unlink()
        with pytest.raises(ValueError, match="Missing or external evidence"):
            bank_sheet.replay(root, safe, doc, row, digest)
        path.write_bytes(saved)


def test_issue_claims_must_match_the_reconstructed_sheet_and_plot(issued):
    root, doc, row, digest = issued
    _, safe = bank_review.inside(root)
    for changed in (
        dict(row, sheet="M-201"),
        dict(row, reopened=1),
        dict(row, text_count=True),
        dict(row, plot=None),
        dict(row, plot=dict(row["plot"], dwg_unchanged=1)),
        dict(row, plot=dict(row["plot"], pdf_reference_pass=1)),
        dict(row, plot=dict(row["plot"], scale_denominator=True)),
        dict(row, plot=dict(row["plot"], reference_measured_mm=25)),
    ):
        with pytest.raises(ValueError, match="Shared issue mismatch"):
            bank_sheet.replay(root, safe, doc, changed, digest)
    with pytest.raises(ValueError, match="native drawing"):
        bank_sheet.replay(root, safe, doc, row, "0" * 64)
    doc["entities"][-1]["text"] = "Other room"
    with pytest.raises(ValueError, match="M-101.json"):
        bank_sheet.replay(root, safe, doc, row, digest)


def test_shared_handoff_replays_each_sheet_once_and_checks_the_copy(issued, monkeypatch):
    root, floor, row, digest = issued
    section, second, other = sheet(root, "M-501")
    live = dict(checked=1, traced=0, openings=[])
    model = root.with_name("model.ifc")
    hashes = {
        "Model": write(model, "fixture"),
        "Brief": write(root / "inputs/brief.json", {}),
        "Revit": write(root / "Air.rvt", "fixture"),
        "Readback": write(root / "reopened.json", {}),
        "Proposal": write(root / "plan.json", {}),
        "Duties": write(root / "performance.json", live),
        "M-101": digest, "M-501": other,
    }
    for name in ("check", "services", "physical-paths"):
        write(root / "NativeReview" / (name + ".json"), {})
    report = (root / "M-101/Drawing.pdf").read_bytes()
    (root / "Performance.pdf").write_bytes(report)
    issue = dict(
        **live, sha256=hashes, sheets=[row, second], pages=1,
        report_sha256=tr.sha(root / "Performance.pdf"),
        native_review={"condensate_routes": 0}, visual_review="pending", revit_exit=0,
        host_warnings=[], construction_approved=False, measured_airflow=False,
    )
    write(root / "issue.json", issue)

    # Limit the fixture to the drawing and transfer boundaries.
    inputs = [hashes["Model"], hashes["Brief"]]
    monkeypatch.setattr(bank_review.banks, "load_source", lambda *_: ({}, {}, {}, inputs))
    monkeypatch.setattr(bank_response, "initial_plan", lambda *_: {})
    monkeypatch.setattr(bank_review.bank_physical, "physical_model", lambda *_: {})
    monkeypatch.setattr(
        bank_review.review_evidence, "certificate", lambda *a, **kw: issue["native_review"]
    )
    monkeypatch.setattr(bank_review.native_checks, "verify", lambda *a, **kw: {})
    monkeypatch.setattr(bank_review.bank_physical, "audit", lambda *_: live)
    monkeypatch.setattr(bank_sheet, "floor", lambda *_: floor)
    monkeypatch.setattr(bank_sheet, "section", lambda *_: section)

    def publish(stream, *_):
        stream.write(report)
        return 1

    monkeypatch.setattr(bank_review.bank_report, "publish", publish)
    copy = root.with_name("delivery")
    with patch.object(drawing, "verify", wraps=drawing.verify) as verify:
        sent = tr.run(model, root, copy)
        assert sent["system"] == "shared" and sent["sheets"] == ["M-101", "M-501"]
        assert verify.call_count == 2
    assert tr.verify(copy, sent["manifest_sha256"])["status"] == "verified_copy"
    result = bank_review.run(None, None, copy)
    assert result["drawing_texts"] == 2 and result["status"] == "replayed"
    hashes["M-999"] = digest
    write(copy / "issue.json", issue)
    with pytest.raises(ValueError, match="drawing hashes"):
        bank_review.run(None, None, copy)
    with pytest.raises(ValueError, match="Changed or incomplete package"):
        tr.verify(copy, sent["manifest_sha256"])
    sidecar = root / "M-101/Drawing.json"
    write(sidecar, dict(row["plot"], reference_measured_mm=15))
    with pytest.raises(ValueError, match="Inconsistent drawing PDF plot records"):
        tr.run(model, root, root.with_name("changed"))
    sidecar.unlink()
    with pytest.raises(ValueError, match="Missing or external evidence Drawing.json"):
        bank_review.run(model, None, root)
    with pytest.raises(ValueError, match="Missing or external evidence Drawing.json"):
        tr.run(model, root, root.with_name("missing"))
