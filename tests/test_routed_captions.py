"""Routed labels in a tight side register, in millimetres of paper."""

from copy import deepcopy

import pytest
import shapely as sh

from bsa.plant import bank_annotation, bank_sheet, routed_sheets


def layout():
    page = bank_sheet.Page(
        dict(
            source="Trial",
            ifc_sha256="1" * 64,
            credit="Trial",
            building="Trial",
            ifc_scope=dict(storey="Trial"),
        ),
        "M-101",
        "Trial",
        50,
        (0, 0),
    )
    page.poly([(96, 116), (104, 116), (104, 124), (96, 124)], "H-UNIT")
    labels = {"S22A": ["SA  S22A", "D125   126.4"]}
    full = {"S22A": [*labels["S22A"], "Rm Office   /   DS22A"]}
    return (
        page,
        {"S22A": (100, 120)},
        (86.5, 80, 113.5, 170),
        [],
        [],
        {"S22A": 6},
        full,
        labels,
    )


def test_narrow_box_preserves_air_volume_diameter_font_and_mark():
    args = layout()
    page, anchors, frame, walls, dims, offsets, full, labels = args
    previous = deepcopy(page.doc)
    baseline = deepcopy(labels)
    with pytest.raises(ValueError):
        routed_sheets.duty_leaders(*args, side=False)
    assert page.doc == previous
    boxes = routed_sheets.duty_leaders(*args, side=True)
    assert labels == baseline and len(boxes) == 1
    assert sh.box(*frame).covers(boxes[0])
    new = page.doc["entities"][len(previous["entities"]) :]
    assert [(e["text"], e["height"]) for e in new if e["kind"] == "text"] == [
        ("SA S22A", 150),
        ("D125 126.4", 150),
    ]
    assert not any(e["kind"] == "line" and e["layer"] != "H-NOTE" for e in new)


def test_no_feasible_caption_is_not_emitted():
    args = layout()
    args[3].append(sh.box(*args[2]))
    previous = deepcopy(args[0].doc)
    with pytest.raises(ValueError):
        routed_sheets.duty_leaders(*args, side=True)
    assert previous == args[0].doc


def test_last_pass_refines_the_original_duty_only(monkeypatch):
    args = layout()
    seen = []

    def solver(*args, **kwargs):
        seen.append(kwargs)
        if not kwargs["refine"]:
            raise ValueError("Full register")
        return [sh.Point(100, 140)]

    monkeypatch.setattr(bank_annotation, "leaders", solver)
    boxes = routed_sheets.duty_leaders(*args, side=True)
    assert len(boxes) == 1 and len(seen) == 4
    assert all(v["spread"] for v in seen)
    assert seen[0]["captions"] == args[-2]
    assert seen[1]["captions"] == seen[-1]["captions"] == args[-1]
    assert seen[2]["captions"]["S22A"] == ["SA S22A", "D125 126.4"]


@pytest.mark.parametrize("reverse", [True, False])
def test_pipe_leader_can_land_beyond_two_shorter_parallel_runs(reverse):
    page = layout()[0]
    # Keep the first page symbol out of the frame used for the three services.
    pair = [(140, 120), (300, 120)]
    if reverse:
        pair.reverse()
    page.line(*pair[0], *pair[1], "H-PIPE-G")
    for layer, y in (("L", 116), ("C", 124)):
        page.line(140, y, 250, y, "H-PIPE-" + layer)
    count = len(page.doc["entities"])
    (box,) = bank_annotation.leaders(
        page,
        {"G": (220, 120)},
        (125, 65, 335, 170),
        [],
        [],
        offsets={"G": 3.5},
        captions={"G": ["G"]},
        line_targets={"G": pair},
    )
    additions = page.doc["entities"][count:]
    assert [e["kind"] for e in additions] == ["line"] * 3 + ["text"]
    tip = additions[0]["end"]
    assert len([e for e in additions[1:3] if e["start"] == tip]) == 2
    pt = sh.Point(tip[0] / 50, tip[1] / 50)
    assert sh.LineString(pair).distance(pt) < 1e-6 and 250 < pt.x < 297
    assert box.covers(pt)
    assert all(box.disjoint(sh.LineString([(140, y), (250, y)])) for y in (116, 124))
    assert additions[-1]["text"] == "G" and additions[-1]["height"] == 150
