"""A short supply run shares one label pocket with three terminal markers."""

from types import SimpleNamespace

import pytest

sh = pytest.importorskip("shapely")
pytest.importorskip("reportlab")

from bsa.model_plan import labels
from bsa.sheet_templates.canvas import Frame, Sheet


def pocket(block_dot=False):
    sheet = Sheet(Frame(40, 0, 0, ()), "synthetic", None, {})
    sheet.line((75, 145), (127, 145))
    run = dict(uid="branch", ref="D01", mark="D", service="SAD", section_mm="D100", centreline_z_m=3.22)
    schedule = dict(issues=[], runs=[run])
    line = sh.LineString([(90, 150), (110, 150)])
    points = [(86, 157), (79, 150), (121, 150)]
    obstacles = [sh.box(10, 95, 330, 280).difference(sh.box(75, 145, 127, 169)),
                 line.buffer(1.16, cap_style="flat"), *(sh.Point(p).buffer(3.1) for p in points)]
    if block_dot:
        # The centreline still clears. Only the 0.44 mm leader dot touches.
        obstacles.append(sh.box(103.35, 151.20, 103.4, 151.24))
    markers = [(dict(uid=f"t{i}", ref=f"T0{i}"), p, "M-NODE", None) for i, p in enumerate(points, 1)]
    return sheet, schedule, dict(obstacles=obstacles, markers=markers, sections=[("branch", line, 1)], rooms=[])


@pytest.mark.parametrize("block_dot", [False, True])
def test_reflow_restores_fields_or_preserves_the_original_entities(block_dot):
    original, schedule, args = pocket(block_dot)
    greedy = labels._layout(original, schedule, **args)
    assert [g["reason"] for g in greedy.gaps] == [
        "duct_reference_in_schedule_only", "duct_level_in_schedule_only"]
    sheet, result, pending = pocket(block_dot)
    labels.annotate(sheet, result, **pending)
    if block_dot:
        assert sheet.rows == original.rows
        assert result["labels"] == greedy.placed and result["issues"] == greedy.gaps
        return
    assert not result["issues"]
    assert sheet.rows[0] == original.rows[0]
    assert {r["uid"]: r["text"] for r in result["labels"]} == {
        "branch": "D01  SAD  D100\nCL Z 3.220 m", "t1": "T01", "t2": "T02", "t3": "T03"}
    rows = {r["id"]: r for r in sheet.rows}
    assert len(rows) == len(sheet.rows)
    for record in result["labels"]:
        assert all(rows[k]["source"] == record["uid"] for k in record["entities"])
    again, other, pending = pocket()
    labels.annotate(again, other, **pending)
    assert again.rows == sheet.rows and other == result


def test_no_retry_on_complete_plan(monkeypatch):
    sheet, schedule, args = pocket()
    args["markers"] = []
    monkeypatch.setattr(labels, "_improves", lambda *_: pytest.fail("unexpected retry"))
    labels.annotate(sheet, schedule, **args)
    assert not schedule["issues"]


@pytest.mark.parametrize("text", ["R 12", "R 12\nSTORE 2", "R 13\nSTORE"])
def test_recovered_duct_field_cannot_cost_a_room_name_or_number(text):
    def layout(room, gaps):
        return SimpleNamespace(placed=[dict(uid="room", text=room)], gaps=gaps)

    original = layout("R 12\nSTORE", [dict(uid="run", reason="duct_level_in_schedule_only")])
    assert not labels._improves(original, layout(text, []))
