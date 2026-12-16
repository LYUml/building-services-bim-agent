"""Equipment tags and aligned dimensions compete for the same clear space."""

from copy import deepcopy

import pytest
import shapely as sh

from bsa import drawing_document
from bsa.plant import bank_sheet, bank_annotation as notes


def pair(spacing=31, drop=34):
    page = bank_sheet.Page(
        dict(source="Geometry fixture", credit="Test", label="HVAC"),
        "M-381",
        "Test",
        60,
        (0, 0),
        register=True,
    )
    frame = (10, 200, 225, 380)

    def box(x, y, w, h, layer):
        page.poly(
            [(x - w, y - h), (x + w, y - h), (x + w, y + h), (x - w, y + h)], layer
        )

    box(115, 300, 93, 2, "A-WALL")
    paths = []
    anchors = {}
    for i, (x, y) in enumerate([(80, 300 - drop), (80 + spacing, 272)], 1):
        paths.append(((x, 300), (x, y)))
        box(x, (307 + y) / 2, 1, (307 - y) / 2, "H-EXTRACT")
        for tag, t in (("VX", 307), ("FVX", y + 12), ("EAVX", y)):
            anchors[f"{tag}{i:03d}"] = (x, t)
            box(x, t, 2.5, 2.5, "H-UNIT")
    return page, anchors, paths, frame


def test_backtrack_both_kinds_of_annotation(monkeypatch):
    calls = []
    joint = notes._joint

    def observed(*args):
        calls.append(len(args[0].doc["entities"]))
        return joint(*args)

    monkeypatch.setattr(notes, "_joint", observed)
    page, anchors, paths, frame = pair()
    count = len(page.doc["entities"])
    notes.branch_annotations(page, anchors, paths, frame)
    assert calls == [count]
    placed = page.doc["entities"][count:]
    assert len({v["id"] for v in placed}) == len(anchors) + len(paths)
    assert {e["text"] for e in placed if e["kind"] == "text"} == set(anchors)
    assert [(e["p1"], e["p2"]) for e in placed if e["kind"] == "dimension"] == [
        (page.pt(*min(path)), page.pt(*max(path))) for path in paths
    ]
    rerun, *args = pair()
    notes.branch_annotations(rerun, *args)
    assert rerun.doc == page.doc
    native, _ = drawing_document.author(page.doc)
    assert sorted(
        round(d.get_measurement()) for d in native.modelspace().query("DIMENSION")
    ) == [1680, 2040]
    for e in placed:
        if e["kind"] != "text":
            continue
        x, y = page.world(*(a / 1000 for a in e["insert"]))
        width = len(e["text"]) * 2.9
        cx, cy = x + width / 2, y + 1.5
        nearest = min(
            anchors, key=lambda k: (anchors[k][0] - cx) ** 2 + (anchors[k][1] - cy) ** 2
        )
        assert nearest == e["text"]


def test_joint_fit_keeps_original_sheet_intact_when_impossible():
    page, anchors, paths, frame = pair()
    original = deepcopy(page.doc)
    with pytest.raises(ValueError, match="M-381"):
        notes.branch_annotations(page, anchors, paths + [paths[0]], frame)
    assert original == page.doc


def test_backtrack_and_limit():
    # The first group has two options. Its first option blocks both choices of the second.
    bounds = sh.box(0, 0, 5, 5)
    options = {
        "a": [("1", bounds), ("2", sh.box(6, 0, 10, 4))],
        "b": [("3", sh.box(0, 0, 2, 2)), ("4", sh.box(2, 2, 6, 4))],
    }
    assert notes._choose(options) == {"a": "2", "b": "3"}
    with pytest.raises(ValueError, match="limit"):
        notes._choose(options, budget=1)
    assert notes._choose({"a": [("first", bounds)], "b": [("second", bounds)]}) is None


def test_conflict_propagates_through_stacked_captions_before_search():
    # "c" has a fixed position that excludes b1. b2 then excludes a1.
    p = sh.box(2, 0, 4, 1)
    q = sh.box(5, 0, 7, 1)
    free = sh.box(-4, 0, -2, 1)
    options = {
        "a": [("a1", q), ("a2", free)],
        "b": [("b1", p), ("b2", q)],
        "c": [("c1", p)],
    }
    assert notes._choose(options, prune=True, budget=3) == {
        "a": "a2",
        "b": "b2",
        "c": "c1",
    }
    assert notes._choose({**options, "d": [("d", free)]}, prune=True) is None
    with pytest.raises(ValueError, match="limit"):
        notes._choose(options, prune=True, budget=2)
