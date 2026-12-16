"""Traceable topology, geometry and lost-ink tests for native air diagrams."""

from pathlib import Path

import ezdxf
import pytest

from bsa import drawing_document
from bsa.plant import (
    duct_cluster,
    routed_schematic as diagram,
    routed_sheets,
    routed_issue,
)
import test_routed_air

design = test_routed_air.design


def test_cluster_uses_leaf_separation_and_descendant_height():
    tree = {"Fan": ["Bend", "Outlet"], "Bend": ["P", "Q"]}
    assert duct_cluster.cluster("Fan", tree) == {
        "P": (0, 0),
        "Q": (1, 0),
        "Bend": (0.5, 1),
        "Outlet": (2.25, 0),
        "Fan": (1.375, 2),
    }
    with pytest.raises(ValueError, match="Repeated"):
        duct_cluster.cluster("Fan", dict(tree, Bend=["Outlet"]))
    with pytest.raises(ValueError, match="Disconnected"):
        duct_cluster.cluster("Fan", dict(tree, Other=["Lost"]))


def sample(design, monkeypatch):
    monkeypatch.setattr(
        routed_issue.ifc_survey, "survey", lambda *args: test_routed_air.survey()
    )
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    plan = routed_issue.build(None, design, design["ifc_sha256"])
    live = dict(items={**plan["nodes"], **plan["ducts"]})
    sheets = dict(routed_sheets.drawings(plan, live))
    assert set(sheets) == {"M-101", "M-201", "M-601"}
    doc = sheets["M-201"]
    cad, _ = drawing_document.author(doc)
    return doc, cad, plan


def check(plan, design, sheet):
    import check_routed_schematic as qa

    rows = {
        k: [r["circuit"], r["a"], r["b"], r["mm"], r["q"]]
        for k, r in plan["ducts"].items()
    }
    losses = {k: r["final"]["path_pa"] for k, r in plan["pressure"].items()}
    seen = set()
    indices = {}
    assert (
        qa.sheet(sheet, design, plan["room_numbers"], rows, losses, seen, indices) == 2
    )
    assert seen == rows.keys()
    assert indices == {k: r["final"]["critical"] for k, r in plan["pressure"].items()}


@pytest.mark.parametrize(
    "fault",
    [
        "room",
        "index",
        "balance",
        "flow",
        "diameter",
        "arrow",
        "branch",
        "node",
        "supply",
        "return",
        "missing",
    ],
)
def test_reopen_then_corrupt_one_duct_diagram(design, monkeypatch, tmp_path, fault):
    doc, cad, plan = sample(design, monkeypatch)
    path = tmp_path / "schematic.dxf"
    cad.saveas(path)
    original = ezdxf.readfile(path)
    check(plan, design, original)
    layers = {"H-UNIT", "H-SUPPLY", "H-EXTRACT"}
    assert routed_sheets.check_marks(doc, path, layers=layers) > 0
    space = original.modelspace()
    if fault in ("arrow", "node", "supply", "return"):
        layer = {"node": "H-UNIT", "return": "H-EXTRACT"}.get(fault, "H-SUPPLY")
        elem = next(
            e
            for e in space
            if e.dxf.layer == layer
            and (fault != "arrow" or (e.dxf.start - e.dxf.end).magnitude < 5)
        )
        space.delete_entity(elem)
        original.saveas(path)
        with pytest.raises(ValueError):
            routed_sheets.check_marks(doc, path, layers=layers)
    else:
        match = {
            "room": "101",
            "index": "INDEX",
            "balance": "Trim ",
            "flow": "D1",
            "diameter": "D1",
            "branch": "Main",
            "missing": "Inlet",
        }[fault]
        mark = next(
            e
            for e in space.query('TEXT[layer=="H-NOTE"]')
            if e.dxf.text.startswith(match)
        )
        if fault == "missing":
            space.delete_entity(mark)
        elif fault == "flow":
            mark.dxf.text = mark.dxf.text.split()[0] + " 0.0"
        elif fault == "diameter":
            mark.dxf.text = "D80 " + mark.dxf.text.split()[-1]
        else:
            mark.dxf.text = "Other"
    with pytest.raises((ValueError, AssertionError)):
        check(plan, design, original)


@pytest.mark.parametrize("depth,width", [(13, 1), (2, 36), (8, 13)])
def test_long_paths_paginate_without_losing_runs(depth, width):
    ducts = {}
    leaves = {}
    for i in range(width):
        prev = "Root"
        for j in range(depth):
            child = f"N{i}.{j}"
            ducts["D" + child] = dict(system="S", circuit="Air", a=prev, b=child)
            prev = child
        leaves[prev] = []
    plan = dict(
        ducts=ducts, pressure=dict(Air=dict(final=dict(root="Root", paths=leaves)))
    )
    found = []
    for batches in diagram.sheets(plan):
        assert sum(p["height"] for p in batches) <= diagram.TOP - diagram.BOTTOM
        for part in batches:
            found.extend(part["links"][k] for k in part["points"] if k != part["start"])
    assert sorted(found) == sorted(ducts)
