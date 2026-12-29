"""Match every printed sheet and unrounded inlet table to the same observations."""

import csv
from pathlib import Path

import ezdxf
import pytest
from bsa.model_schedules import paginate
from bsa.model_schedules.locator import BASE, LEFT, RIGHT, TOP, location
from bsa.readback.codec import dump_json, load_json
from bsa.sheet_templates.canvas import Frame
from bsa.source_refs import file_hash

from bsa import plan_review, workspace

pytest.importorskip("reportlab")
pytest.importorskip("shapely")
pypdf = pytest.importorskip("pypdf")
EXAMPLE = workspace.ROOT / "examples/model-readback"
SOURCE = EXAMPLE / "model.json"
OPTIONS = dict(
    adapter="exchange",
    frame="office-local",
    brief=EXAMPLE / "duties.json",
    sheet=EXAMPLE / "sheet.json",
    context=EXAMPLE / "floor-context.json",
    schedules=True,
)


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    return tmp_path / "plan"


def _csv(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def test_schedule_page_proof_and_quantities(root):
    report = plan_review.run(SOURCE, root, **OPTIONS)
    assert plan_review.verify(SOURCE, root, **OPTIONS)["replayed"]
    book = report["sheet_set"]
    assert book["pages"] == 2 and book["index_only"] == 0
    assert book["records"] == dict(inlets=3, equipment=1, terminals=2, rooms=1, branches=1)
    view = book["schedules"][0]
    assert view["pdf"]["reference_measured_mm"] == pytest.approx(50, abs=0.001)
    assert view["drawing"]["paper_space"]["locked"]
    assert view["pdf"]["text"]["strings"] > 150
    pages = pypdf.PdfReader(root / "drawings.pdf").pages
    assert len(pages) == 2
    assert "1 OF 2" in pages[0].extract_text() and "2 OF 2" in pages[1].extract_text()
    assert "H x A" in pages[1].extract_text() and "1.415" in pages[1].extract_text()
    schedule = load_json(root / "schedule.json")
    assert schedule["rooms"][0]["points"] == 2 and schedule["rooms"][0]["volume_m3"] == pytest.approx(144)
    index = _csv(root / "duct-inlets.csv")
    assert index[0]["peer_uid"] == "unit" and index[0]["peer_port"] == "out"
    assert float(index[0]["velocity_m_s"]) == schedule["inlets"][0]["velocity_m_s"] != 1.415
    points = _csv(root / "terminal-points.csv")
    assert {p["room"] for p in points} == {"S01"}
    assert {p["location"] for p in points} == {"located"} and all(p["grid"] for p in points)
    spec = load_json(root / "schedule-02.json")
    items = spec["entities"]
    assert {e["source"] for e in items if e["classification"] == "design_target"} == {
        file_hash(OPTIONS["brief"])
    }
    assert any(
        e["classification"] == "calculated" and e.get("text") == "1.415" and e["source"] == "trunk"
        for e in items
    )
    assert all(e["source"] for e in items)
    drawing = ezdxf.readfile(root / "schedule-02.dxf")
    assert not drawing.audit().errors and len(drawing.modelspace()) == len(items)


@pytest.mark.parametrize("total", [0, 1, 32, 33, 34, 35, 36, 68, 69, 70, 300])
def test_page_cuts_repeat_headers_and_cover_records_once(total):
    counts = dict(inlets=total, equipment=4, terminals=total + 3, rooms=23, branches=8)
    pages = paginate(counts)
    records = {key: [] for key in counts}
    for group in pages:
        assert sum(15 + 7 * s["count"] for s in group) <= 257
        for s in group:
            assert s["count"] > 0
            records[s["key"]].extend(range(s["start"], s["start"] + s["count"]))
    assert records == {key: list(range(n)) for key, n in counts.items()}


def test_plan_grid_is_bounded_and_top_down():
    frame = Frame(1, 0, 0, ())
    assert location(frame, (LEFT / 1000, TOP / 1000)) == "A1"
    assert location(frame, (RIGHT / 1000, BASE / 1000)) == "H5"
    assert location(frame, (0, 0)) is None
    assert location(frame, None) is None


def test_large_schedule_unknown_elevations_and_untrusted_marks(root):
    doc = load_json(SOURCE)
    doc["spaces"][0]["height_m"] = None
    doc["elements"].extend(
        dict(uid=f"unplaced-{i}", role="terminal", mark=f"X{i}", ports=[]) for i in range(68)
    )
    doc["elements"][-1]["mark"] = " =1+1"
    doc["elements"][-2]["mark"] = "X" * 180
    doc["elements"][-3]["origin_m"] = [-2, 3, 2.6]
    path = root.parent / "expanded.json"
    dump_json(path, doc)
    report = plan_review.run(path, root, **dict(OPTIONS, context=None))
    assert report["sheet_set"]["pages"] >= 4
    assert report["sheet_set"]["index_only"] == 1
    rows = _csv(root / "terminal-points.csv")
    assert len(rows) == 70
    assert "' =1+1" in {r["mark"] for r in rows}
    assert "-2" in {r["x_m"] for r in rows}
    assert {r["location"] for r in rows} == {"unassessed"} and all(not r["room"] for r in rows)
    assert load_json(root / "schedule.json")["rooms"][0]["points"] is None
    pages = pypdf.PdfReader(root / "drawings.pdf").pages
    printed = " ".join(p.extract_text() for p in pages[1:])
    assert all(printed.count(row["ref"]) == 1 for row in rows)


@pytest.mark.parametrize(
    "file",
    [
        "drawings.pdf",
        "schedule-02.pdf",
        "schedule-02.dxf",
        "schedule-02.json",
        "duct-inlets.csv",
        "terminal-points.csv",
    ],
)
def test_replay_does_not_trust_the_bound_pdf_or_data_files(root, file):
    plan_review.run(SOURCE, root, **OPTIONS)
    path = root / file
    if path.suffix == ".dxf":
        doc = ezdxf.readfile(path)
        next(e for e in doc.modelspace().query("TEXT") if e.dxf.text == "1.415").dxf.text = "4.000"
        doc.saveas(path)
    elif path.suffix == ".json":
        path.write_text("{}")
    else:
        path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError):
        plan_review.verify(SOURCE, root, **OPTIONS)
