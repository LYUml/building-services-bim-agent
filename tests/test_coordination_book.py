"""End-to-end air coordination drawings from the redistributable two-room fixture."""

from copy import deepcopy
from io import BytesIO
import re
from types import SimpleNamespace

import pytest
from bsa.air_coordination import review
from bsa.coordination_book import source
from bsa.readback.codec import dump_json, load_json
from bsa.source_refs import file_hash
from test_roomair_coordination import _fixture, _slim, _supply

from bsa import coordination_book, work_area
from bsa.roomair import coordination


@pytest.fixture
def work(monkeypatch):
    pytest.importorskip("ifcopenshell")
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        yield root


def _issue(work, *, slim=False):
    occ = _slim(work) if slim else coordination.occupancy(*_fixture(work))
    target = work / "issue"
    report = coordination.issue(occ, _supply(occ), target)
    assert report["counts"]["proposed_sleeves"] == 1
    return target


def _snapshot(folder):
    return {p.name: (p.stat().st_mtime_ns, file_hash(p)) for p in folder.iterdir()}


def _printed_references(path):
    """Click the centre of each printed margin reference and read the destination title block."""
    from pypdf import PdfReader
    from reportlab.pdfbase.pdfmetrics import stringWidth

    reader = PdfReader(path)
    pages = {p.indirect_reference.idnum: p for p in reader.pages}
    hits = []
    for page in reader.pages:
        links = [ref.get_object() for ref in page.annotations or ()]

        def visit(text, cm, tm, font, size):
            if tm[4] < 337 or tm[5] < 167:
                return
            for number in re.finditer(r"\bV(?:-01)?-[0-9]{3}\b", text):
                face = font["/BaseFont"][1:]
                width = stringWidth(number[0], face, size)
                x = (tm[4] + stringWidth(text[:number.start()], face, size) + width / 2) * cm[0]
                y = (tm[5] + size / 3) * cm[3]
                (target,) = [item for item in links for a, b, c, d in [item["/Rect"]]
                             if a < x < c and b < y < d]
                left, _, right, _ = target["/Rect"]
                assert right - left == pytest.approx(width * cm[0], abs=0.01)
                actual = pages[target["/Dest"][0].idnum]
                assert number[0] in actual.extract_text().splitlines()
                hits.append((number[0], tm[5]))

        page.extract_text(visitor_text=visit)
    return hits


def test_margin_references_share_a_line_repeat_and_wrap():
    pytest.importorskip("reportlab")
    from bsa.coordination_sheets.common import Book, Frame, LAYERS, Register, View, begin, close
    from bsa.sheet_templates import binding, pdf

    views = (View("001", "INDEX", "index"), View("101", "FLOOR", "floor"),
             View("102", "PLAN", "supply"), View("201", "DUCTS", "runs"))
    book = Book(SimpleNamespace(failures=()), Register("V-01"), "fixture", views)
    pages, links = [], []
    for view in views:
        frame = Frame(100, 1234, -3210, ()) if view.kind in ("floor", "supply") else None
        sheet = begin(book, view, view.title, frame=frame)
        lines = [
            "V-01-102 / V-01-201, V-01-102.",
            "Check supply and ventilation conditions in the duct register V-01-201.",
        ] if view.kind == "floor" else []
        sections = [("NOTES", lines), ("DETAILS", []), ("REVIEW", [])]
        spec, _, refs = close(book, view, sheet, "01", "Air", "Review only.", sections)
        pages.append((book.number(view), BytesIO(pdf.render(spec, LAYERS))))
        links.extend(refs)
    hits = _printed_references(BytesIO(binding.join("References", pages, links)))
    assert [number for number, _ in hits] == ["V-01-102", "V-01-201"] * 2
    assert hits[0][1] == hits[1][1] == hits[2][1]
    assert hits[0][1] - hits[3][1] > 8


@pytest.mark.parametrize("slim", [True, False])
def test_a3_book_rereads_all_sources_and_never_approves(work, slim):
    pytest.importorskip("reportlab")
    pytest.importorskip("manifold3d")
    target = _issue(work, slim=slim)
    before = _snapshot(target)
    out = work / "proof"
    register = work / "sheet.json"
    frame = load_json(target / "coordination.json")["frame"]
    dump_json(register, dict(schema="bsa.plan-sheet/1", drawing_no="V", frame=frame, project="Two rooms"))
    opts = dict(sheet=register, solids=slim)
    answer = coordination_book.run(target, out, **opts)
    assert answer["status"] == "HOLD"
    assert answer["pages"] == 7 and answer["links"] >= 12 and answer["cross_system_pairs"] == 30
    assert [key for key, _ in _printed_references(out / "drawings.pdf")] == [
        "V-102", "V-201", "V-201", "V-102", "V-102", "V-101", "V-101",
    ]
    assert (
        not answer["construction_approved"]
        and not answer["design_accepted"]
        and not answer["wall_openings_cut"]
    )
    if slim:
        assert answer["solid_check"]["checked_pairs"] == 30 and answer["failures"]
    else:
        assert answer["solid_check"] is None and not answer["service_access"]["any_hand_each_room"]
    saved = load_json(out / "review.json")
    assert len(saved["openings"]) == 1 and saved["openings"][0]["approval"] == "required"
    for proof in saved["proofs"][1:3]:
        assert proof["drawing"]["geometry"]["checked_axes"] == 1
        assert proof["drawing"]["geometry"]["maximum_error_mm"] < 1e-5
    issued = _snapshot(out)
    assert coordination_book.verify(target, out, **opts) == dict(answer, replayed=True)
    assert before == _snapshot(target) and issued == _snapshot(out)
    if not slim:
        return
    for name in ("ducts.csv", "access.csv", "sheet-001.json", "sheet-101.pdf", "drawings.pdf", "review.json"):
        p = out / name
        raw = p.read_bytes()
        p.write_bytes(b"{}")
        with pytest.raises(ValueError):
            coordination_book.verify(target, out, **opts)
        p.write_bytes(raw)
    import ezdxf

    p = out / "sheet-102.dxf"
    doc = ezdxf.readfile(p)
    (line,) = [item for item in doc.modelspace() if item.dxf.layer == "M-OA-AXIS"]
    line.dxf.start = (0, 0, 0)
    doc.saveas(p)
    with pytest.raises(ValueError):
        coordination_book.verify(target, out, **opts)


def test_review_rejects_unbound_or_relabelled_records(work):
    folder = _issue(work)
    origin = source.reopen(folder, solids=False)
    level = origin.level
    duties = load_json(folder / "duties.json")
    tables = {n: (folder / n).read_bytes() for n in ("clearance.csv", "sleeves.csv")}
    for keys, value in [
        (("construction_approved",), True),
        (("wall_openings_cut",), True),
        (("counts", "ports"), 18),
        (("room_air", "circuits", 0, "indoor"), "Other"),
        (("room_air", "circuits", 0, "supply", "length_m"), 8),
        (("supply", "deliveries", 0, "flow_l_s"), 22),
        (("clearance", "minimum_gap_m"), 0.98),
        (("sleeves", 0, "approval"), "approved"),
        (("sleeves", 0, "entry_m"), [0, 1, 2]),
        (("sleeves", 0, "door_head_clearance_m"), 0.95),
        (("sleeves", 0, "projected_clear_width_m"), 2.4),
        (("sleeves",), []),
    ]:
        test = deepcopy(origin.report)
        target = test
        for k in keys[:-1]:
            target = target[k]
        target[keys[-1]] = value
        with pytest.raises(ValueError):
            review.rebuild(level.model, test, duties, tables)
    with pytest.raises(ValueError, match="separate"):
        coordination_book.run(folder, folder / "bad")
    for name in source.FILES:
        path = folder / name
        data = path.read_bytes()
        path.write_bytes(b"{}")
        with pytest.raises(ValueError, match="hashes"):
            source.reopen(folder, solids=False)
        path.write_bytes(data)
