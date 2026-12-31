"""Geometric regressions for printed outdoor-air labels, passages and sections."""

from dataclasses import replace
from io import BytesIO
from itertools import combinations

import pytest
import shapely as sh
from bsa.coordination_book import source
from bsa.coordination_sheets import LAYERS, book, compose, leaders
from bsa.sheet_templates import Register, pdf
from bsa.sheet_templates.canvas import dimension_text
from shapely.affinity import rotate
from test_coordination_book import _issue

from bsa import work_area


@pytest.mark.parametrize("angle", [0, 20, -35, 90])
def test_leaders_start_at_the_marked_edge_and_clear_neighbours(angle):
    def box(*bounds):
        return rotate(sh.box(*bounds), angle, origin=(172, 154))

    marks = {
        "feed": box(165, 142, 178, 155),
        "duct": box(146, 145, 165, 152),
        "branch": box(139, 152, 146, 182),
        "terminal": box(135, 182, 150, 197),
    }
    # Occlude both banks, the bend and a proposed wall passage.
    context = [
        box(198, 129, 224, 159), box(90, 129, 110, 159),
        box(139, 145, 146, 152), box(137, 162, 148, 169),
    ]
    lines = leaders.place(marks, context)
    assert lines.keys() == marks.keys()
    assert leaders.place(dict(reversed(marks.items())), context) == lines
    for key, line in lines.items():
        assert sh.Point(line.coords[0]).distance(marks[key].boundary) < 1e-7
        assert not line.intersects(marks[key].buffer(-0.001))
        assert line.interpolate(2).distance(marks[key]) > leaders.RADIUS
        others = [shape for uid, shape in marks.items() if uid != key]
        assert all(line.distance(part) > 0.52 for part in others + context)
    for a, b in combinations(lines.values(), 2):
        assert a.distance(b) > 0.52
        x, y = a.coords[-1]
        u, v = b.coords[-1]
        assert x != u or abs(y - v) > 12


def _proof(layout, number):
    view = next(v for v in layout.views if v.key == number)
    spec, bar, links = compose(layout, view)
    pdf.inspect(BytesIO(pdf.render(spec, LAYERS)), bar, spec, ())
    return spec["entities"], [(layout.views[link.target].key, link.area) for link in links]


def test_printed_passages_keep_each_wall_and_show_flush_clearances(monkeypatch):
    pytest.importorskip("ifcopenshell")
    pytest.importorskip("reportlab")
    with work_area.scratch() as root:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(root))
        original = source.reopen(_issue(root), solids=False)
    # Drafting-only fixture. Exercise three passages on one run without changing the IFC.
    (cut,) = original.level.crossings
    cuts = []
    for i in range(3):
        row = dict(cut, wall=f"W{i + 1}")
        for key in ("entry_m", "exit_m"):
            x, y, z = cut[key]
            row[key] = [x - 0.25 * i, y, z]
        cuts.append(row)
    level = replace(original.level, crossings=tuple(cuts))
    layout = book(level, Register("M"), original.hashes["combined.ifc"])
    plan, links = _proof(layout, "102")
    register, rows = _proof(layout, "201")
    assert any("P01-P03" in e.get("text", "") for e in plan)
    assert any(e.get("text") == "P01-P03" for e in register)
    assert any(key == "001" and box[0] > 300 for key, box in rows)
    assert any(key == "001" and box[1] > 40 for key, box in links)
    boxes = {key: sh.box(*area) for key, area in links if key.startswith("3")}
    assert set(boxes) == {"301", "302", "303"}
    assert all(a.disjoint(b) for a, b in combinations(boxes.values(), 2))
    assert boxes["301"].centroid.x > boxes["302"].centroid.x > boxes["303"].centroid.x
    assert any(e["layer"] == "M-CUT" and e["kind"] == "line" for e in plan)
    section, _ = _proof(layout, "301")
    values = [dimension_text(e) for e in section if e["kind"] == "dimension"]
    assert values[-4:] == ["115", "250", "135", "500"]
    flush = dict(cut, wall_top_m=cut["entry_m"][2] + cut["reserved_width_m"] / 2)
    tight = replace(layout.level, crossings=(flush,))
    section, _ = _proof(book(tight, layout.register, layout.source), "301")
    assert any("TOP GAP   0.0" in e.get("text", "") for e in section)
    assert all(e["p1"] != e["p2"] for e in section if e["kind"] == "dimension")
