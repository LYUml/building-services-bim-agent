"""Paper-space checks for the shared engineering title block and north mark."""

from io import BytesIO
from math import atan2, degrees, dist

import ezdxf
import pytest

pytest.importorskip("reportlab")
pytest.importorskip("shapely")
pypdf = pytest.importorskip("pypdf")

from bsa import plan_review, workspace
from bsa.model_plan.page import LAYERS
from bsa.model_schedules import locator
from bsa.readback.codec import dump_json, load_json
from bsa.sheet_templates import Register, draw_border, draw_title_block
from bsa.sheet_templates.a3 import _north
from bsa.sheet_templates.canvas import Frame, Sheet, text_width

ROOT = workspace.ROOT / "examples/model-readback"
BASE = load_json(ROOT / "sheet.json")
REVISION = dict(date="2026-12-31", revision="P01", change="COORDINATION TEST")


def _sheet():
    return Sheet(Frame(1, 0, 0, ()), "model", None, LAYERS)


def test_a3_registered_plan_is_legible_and_keeps_the_review_fields(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    path, out = tmp_path / "register.json", tmp_path / "plan"
    dump_json(path, dict(BASE, **REVISION, north_clockwise_deg=290, north_basis="Test direction"))
    options = dict(adapter="exchange", frame="office-local", sheet=path, details=True)
    result = plan_review.run(ROOT / "model.json", out, **options)
    assert plan_review.verify(ROOT / "model.json", out, **options)["replayed"]
    cad = ezdxf.readfile(out / "plan.dxf").modelspace()
    scale = result["pdf"]["scale_denominator"]
    text = cad.query("TEXT")
    headings = {"REV.", "DATE", "CHK.", "PREPARED BY", "CHECKED BY", "APPROVED BY", "DRAWING NO."}
    assert headings <= {e.dxf.text for e in text if e.dxf.height / scale >= 2}
    pages = pypdf.PdfReader(out / "drawings.pdf").pages
    for page in pages:
        printed = page.extract_text()
        assert all(value in printed for value in (*REVISION.values(), "M-01", "NOT FOR CONSTRUCTION"))
    assert not result["construction_issue"]
    assert not any(e.get("text") == "N" for e in load_json(out / "schedule-02.json")["entities"])


def test_north_sweep_clears_grid_ticks_and_outer_dimension_extensions():
    from bsa.sheet_templates import linework, pdf, proof
    from shapely import LineString, Point, union_all

    base = _sheet()
    draw_border(base)
    locator.draw(base)
    base.dim((31, 266), (313, 266), 10)
    base.dim((31, 102), (31, 266), 10)
    spec = base.spec(50, "EXTENTS", "M-01")
    page = pypdf.PdfReader(BytesIO(pdf.render(spec, LAYERS))).pages[0]
    _, paths, radii = linework.measure(page, spec)
    obstacles = union_all(
        [LineString(p).buffer(r) for p, r in zip(paths, radii, strict=True)]
        + [r["area"] for r in proof._labels(page)]
    )
    for angle in range(360):
        sheet = _sheet()
        _north(sheet, angle, "register")
        assert {e["source"] for e in sheet.rows} == {"register"}
        ring = next(e for e in sheet.rows if e["kind"] == "circle")
        centre = ring["center"]
        letter = next(e for e in sheet.rows if e.get("text") == "N")
        x, y = letter["insert"]
        h = letter["height"]
        w = text_width("N", h, True)
        assert (x + w / 2, y + h / 2) == pytest.approx(centre)
        assert dist(centre, (x, y - h * 0.207 / 0.718)) < ring["radius"] - 0.5
        arrow = next(e for e in sheet.rows if e["kind"] == "polyline")
        tip = max(arrow["points"], key=lambda p: dist(p, centre))
        bearing = degrees(atan2(tip[0] - centre[0], tip[1] - centre[1]))
        assert (bearing - angle + 180) % 360 - 180 == pytest.approx(0, abs=1e-8)
        stroke = LAYERS[arrow["layer"]][1] / 200
        assert dist(tip, centre) > ring["radius"]
        assert Point(centre).distance(obstacles) > dist(tip, centre) + stroke + 0.5


def test_long_labels_stay_complete_and_do_not_issue_approval():
    from bsa.sheet_templates import pdf

    record = Register.parse(
        BASE | REVISION | dict(change="X" * 18, drawing_no="A" * 18, hold="installation"),
        BASE["frame"],
    )
    sheet = _sheet()
    draw_border(sheet)
    bar = ((20, 20), (70, 20))
    sheet.line(*bar)
    title = "NORTH OFFICE AIR DISTRIBUTION PLAN"
    draw_title_block(sheet, record, "register", discipline="MECHANICAL", title=title, page=18, pages=18)
    rows = {e["text"]: e for e in sheet.rows if e["kind"] == "text"}
    assert {record.change, record.drawing_no, title, "18 OF 18", "INSTALLATION ON HOLD"} <= rows.keys()
    assert all(rows[x]["source"] == "register" for x in (record.change, record.drawing_no, record.date))
    assert min(e["height"] for e in rows.values()) >= 1.72
    spec = sheet.spec(50, title, record.drawing_no)
    pdf.inspect(BytesIO(pdf.render(spec, LAYERS)), bar, spec, [])
    with pytest.raises(ValueError, match="too wide"):
        draw_title_block(_sheet(), record, "register", discipline="MECHANICAL", title="X" * 120)
    with pytest.raises(ValueError, match="ASCII"):
        draw_title_block(_sheet(), record, "register", discipline="MECHANICAL", title="風管平面圖")
    long_project = Register.parse(dict(BASE, project="OFFICE AIR " * 8 + "PLAN"), BASE["frame"])
    with pytest.raises(ValueError, match="shorter project"):
        draw_title_block(_sheet(), long_project, "register", discipline="MECHANICAL", title=title)


@pytest.mark.parametrize(
    "edit", [dict(approved_by="A"), dict(contact="A"), dict(date="31 December 2026"), dict(project="機電")]
)
def test_unsupported_fields_dates_and_non_ascii_are_rejected(edit):
    with pytest.raises(ValueError):
        Register.parse(BASE | edit, BASE["frame"])
