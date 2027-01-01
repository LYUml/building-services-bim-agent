"""Check allocated plan callouts and the independent AutoCAD geometry readback."""

import ezdxf
import pytest
import shapely as sh

from bsa.air_floor_labels import layout
from bsa import storey_plan_ink
from bsa.storey_sheet_check import plan_labels


def room(number, left, right):
    return dict(
        id=number,
        uid=str(number),
        loops_mm=[[[left, 0, 0], [right, 0, 0], [right, 5000, 0], [left, 5000, 0]]],
    )


def plan(obstructions):
    tags = [
        dict(key="room-1", text="Meeting room", xy_mm=[2500, 1900]),
        dict(
            key="terminal-T",
            text="SA 5   D 125 mm\r50.00 L/s",
            xy_mm=[-2600, 3675],
            leader_mm=[30, 2475],
        ),
    ]
    job = dict(notes=tags)
    frame = dict(
        rooms=[room(1, 0, 5000), room(2, -6000, -150)],
        elements=[],
        plan_obstructions=obstructions,
    )
    layout(job, frame, dict(terminal=dict(room_uid="1")))
    return job


def test_tag_stays_on_its_side_of_the_wall_and_clears_obstacles():
    obstacle = dict(bounds_mm=[[300, 1700, 0], [1800, 3000, 2700]])
    work = plan([obstacle])
    assert work == plan([obstacle])
    n = work["notes"][1]
    assert n["region"] == "1" and n["leader_mm"] == [30, 2475]
    x, y = n["xy_mm"]
    assert x > 0 and (x >= 1800 or y >= 3300 or y <= 1700)
    assert sh.from_wkt(work["label_regions"]["1"]).covers(
        sh.LineString([n["leader_mm"], [x, y]])
    )


def test_refuse_a_tag_that_can_only_fit_across_the_partition():
    obstacle = dict(bounds_mm=[[-20, 0, 0], [5001, 5001, 3200]])
    with pytest.raises(ValueError, match="terminal-T"):
        plan([obstacle])


def labels():
    ms = ezdxf.new().modelspace()
    ms.add_line((0, 0), (1300, 0), dxfattribs={"layer": "Wall"})
    notes = []
    for i, y in enumerate([600, 300]):
        text = f"Office {i}"
        ms.add_text(text, dxfattribs={"height": 84, "insert": (100, y)})
        notes.append(dict(text=text, key=f"room-{i}", xy_mm=[100, y], region="A"))
    return ms, notes


def test_reopened_anchor_can_be_correct_but_text_still_masks_a_wall():
    ms, notes = labels()
    assert plan_labels(ms, notes, 25) == 2
    assert plan_labels(ms, notes, 25, {"A": sh.box(0, 0, 1200, 800).wkt}) == 2
    with pytest.raises(ValueError, match="boundary"):
        plan_labels(ms, notes, 25, {"A": sh.box(0, 0, 200, 800).wkt})


def test_no_duplicate_or_overlapping_text():
    ms, notes = labels()
    areas = {"A": sh.box(0, 0, 1200, 800).wkt}
    ms.query("TEXT")[1].dxf.insert = (100, 560)
    notes[1]["xy_mm"] = [100, 560]
    with pytest.raises(ValueError, match="another note"):
        plan_labels(ms, notes, 25, areas)
    ms.add_text("Office 0", dxfattribs={"height": 84, "insert": (100, 600)})
    with pytest.raises(ValueError, match="ambiguous"):
        plan_labels(ms, notes, 25, areas)


def test_actual_block_door_arc_prevents_cover_and_changes_the_layout():
    ms, notes = labels()
    symbol = ms.doc.blocks.new("Entrance")
    symbol.add_arc((0, 0), 500, 0, 120, dxfattribs={"layer": "swing"})
    ms.add_blockref("Entrance", (280, 140))
    with pytest.raises(ValueError, match="obscures"):
        plan_labels(ms, notes, 25, {"A": sh.box(0, 0, 1200, 800).wkt})
    tree, stats = storey_plan_ink.read(ms)
    assert stats == {"LINE": 1, "ARC": 1}
    frame = dict(rooms=[room(1, -700, 3000)], elements=[])
    order = dict(terminal=dict(room_uid="1"))
    note = dict(key="room-1", text="Room", xy_mm=[280, 640])
    first = dict(notes=[dict(note)])
    layout(first, frame, order)
    corrected = dict(notes=[dict(note)])
    layout(corrected, frame, order, tree)
    assert corrected["notes"][0]["xy_mm"] != first["notes"][0]["xy_mm"]


def test_check_shaft_attachment_and_reject_a_leader_through_another_note():
    from ezdxf import bbox

    ms, notes = labels()
    notes[0].update(key="terminal-a", leader_mm=[1140, 640])
    region = {"A": sh.box(0, 0, 1200, 800).wkt}
    with pytest.raises(ValueError, match="leader"):
        plan_labels(ms, notes, 25, region)
    # Font substitution changes the width of Office 0 across hosts.
    # Probe both sides of the six-paper-mm landing limit in model units.
    right = bbox.extents([ms.query("TEXT")[0]]).extmax.x
    limit = right + 6 * 25
    shaft = ms.add_line((1140, 640), (limit + 1, 640))
    with pytest.raises(ValueError, match="Detached"):
        plan_labels(ms, notes, 25, region)
    shaft.dxf.end = (limit - 1, 640)
    assert plan_labels(ms, notes, 25, region) == 2
    notes[0]["leader_mm"] = [270, 75]
    shaft.dxf.start = (270, 75)
    with pytest.raises(ValueError, match="crosses"):
        plan_labels(ms, notes, 25, region)


def test_no_unbounded_curve_sampling_or_empty_plan():
    ms = ezdxf.new().modelspace()
    with pytest.raises(ValueError, match="No plan curves"):
        storey_plan_ink.read(ms)
    ms.add_circle((0, 0), 1e12)
    with pytest.raises(ValueError, match="limit"):
        storey_plan_ink.read(ms)


def test_unrelated_line_on_the_annotation_layer_still_counts():
    ms, notes = labels()
    ms.add_line((140, 525), (140, 700))
    with pytest.raises(ValueError, match="obscures"):
        plan_labels(ms, notes, 25, {"A": sh.box(0, 0, 1200, 800).wkt})


def test_preflight_exports_one_plan_and_records_all_sheets(monkeypatch):
    from types import SimpleNamespace
    from bsa import native_air_change as host

    class Ids(list):
        Add = list.append

    class Waiting(Exception):
        pass

    def wait(_):
        raise Waiting

    record = {}
    sheets = [dict(number="M1", id=3), dict(number="M2", id=5)]
    api = SimpleNamespace(
        ElementId=int,
        DWGExportOptions=SimpleNamespace,
        ExportUnit=SimpleNamespace(Millimeter=1),
    )
    job = dict(preview="sheets", preview_dir="plan", label_decision="approval")
    monkeypatch.setattr(host, "JOB", job, raising=False)
    monkeypatch.setattr(host, "List", {int: Ids}, raising=False)
    monkeypatch.setattr(host, "DB", api, raising=False)
    monkeypatch.setattr(host, "publish", record.__setitem__, raising=False)
    monkeypatch.setattr(host, "await_instruction", wait, raising=False)
    monkeypatch.setattr(host, "inspect_documents", lambda *_: sheets, raising=False)
    doc = SimpleNamespace(Export=lambda _dir, _name, ids, _opt: ids == [3])
    with pytest.raises(Waiting):
        host.review_air_sheet(doc, set(), dict(plan_sheet="M1"))
    assert record["sheets"] == sheets
