"""Analytic coverage, editable maps and checks against independently clipped rooms."""

import json
import math
from pathlib import Path

import pytest
import shapely as sh
from shapely import affinity

from bsa import drawing_document
from bsa.plant import (
    circular_area,
    room_trees,
    room_outlets,
    outlet_plan,
    routed_sheets,
)
from test_room_layout import compile_rooms, PIN
from test_room_outlets import brief


def test_port_credit_and_licence():
    data = json.loads(Path(circular_area.__file__).with_suffix(".json").read_text())
    assert data["license"] == "CC0"
    assert data["revision"] == "a699a7a26a2e61d0fdac07fc3f062c7661420009"
    assert (
        data["sha256"]["content/geometry/CirclePolygonIntersection.h"]
        == "62fe2b919962f66e62fd82c0053542d8ea0bfcb3bd38125d407d5747db267d06"
    )


@pytest.mark.parametrize(
    "pt,radius,area",
    [
        ((0, 0), 1, math.pi),
        ((1, 1), 1, math.pi / 4),
        ((1, 0), 1, math.pi / 2),
        ((5, 5), 1, 0),
        ((2, 0), 1, 0),
        ((0, 0), 2, 4),
        ((0, 0), math.sqrt(2), 4),
    ],
)
def test_polygon_intersection_orientations(pt, radius, area):
    square = sh.Polygon([(-1, -1), (-1, -1), (1, -1), (1, 1), (-1, 1)])
    for ring in (square, sh.reverse(square)):
        assert circular_area.covered(ring, pt, radius) == pytest.approx(area, abs=1e-10)
        far = affinity.translate(ring, 170000, 390000)
        assert circular_area.covered(
            far, (pt[0] + 170000, pt[1] + 390000), radius
        ) == pytest.approx(area, abs=1e-9)


@pytest.mark.parametrize("r", [0, -1, math.nan, math.inf])
def test_bad_circle(r):
    with pytest.raises(ValueError):
        circular_area.covered(sh.box(0, 0, 5, 5), (0, 0), r)


def test_concave_room_against_dense_boolean():
    room = sh.box(-4, -3, 6, 6).difference(sh.box(1, 0, 10, 10))
    for p in [(-3, 0), (0, -1), (3, 2), (7, 3)]:
        for r in (0.6, 2, 3.141, 5, 14):
            a = circular_area.covered(room, p, r)
            b = room.intersection(sh.Point(p).buffer(r, quad_segs=4096)).area
            assert a == pytest.approx(b, abs=2e-6)


def test_stationary_turns_preserve_stations_and_remove_a_bend():
    ends = [-0.8, 0.8]
    alternatives = list(room_trees.centred_branches(ends, 0.55))
    assert alternatives == [[0, 0.8], [-0.8, 0]]
    assert ends == [-0.8, 0.8]
    assert not list(room_trees.centred_branches([-0.4, 0.4], 0.55))
    assert not list(room_trees.centred_branches([-0.8, 0, 0.8], 0.55))
    for pair in alternatives:
        (flows,) = room_trees.trees(pair, [0.65], 1.3, 125)
        assert len(flows) == 4 and flows[(0.0, 0.0), (0.0, 0.65)] == 250
        assert sum(q for (_, b), q in flows.items() if b[1] == 1.3) == 250


def example():
    data, spec = brief()
    spec["supply_outlets"]["plan_limits"] = dict(min_wall_m=0.3, min_coverage=0.82)
    return data, spec


@pytest.mark.parametrize(
    "fault", ["wall", "coverage", "unknown", "negative", "over", "bool"]
)
def test_scope_and_infeasible_areas(fault):
    data, spec = example()
    limits = spec["supply_outlets"]["plan_limits"]
    if fault == "wall":
        limits["min_wall_m"] = 2.2
    if fault == "coverage":
        limits["min_coverage"] = 1
    if fault == "unknown":
        limits["extra"] = 1
    if fault == "negative":
        limits["min_wall_m"] = -0.01
    if fault == "over":
        limits["min_coverage"] = 1.1
    if fault == "bool":
        limits["min_coverage"] = True
    with pytest.raises(ValueError):
        compile_rooms(data, spec)


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "duty",
        "gap",
        "hatch",
        "centre",
        "wall",
        "table",
        "cell",
        "symbol",
        "displaced",
        "omit",
        "observation",
        "leader",
        "extra_row",
    ],
)
def test_independent_area_review(monkeypatch, fault):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_room_layout as review
    import check_outlet_plan as reader

    data, spec = example()
    _, plan, study = compile_rooms(data, spec)
    plan["design_sha256"] = PIN
    (pair,) = outlet_plan.drawings(plan, routed_sheets.cover(plan))
    name, doc = pair
    assert name == "M-801"
    cad = drawing_document.author(doc)[0]
    model = cad.modelspace()
    outline = sh.box(0, 0, 4, 4)
    ends = study["issued"]["T"]["outlets"]
    cells = room_outlets.coverage(ends)
    assert (
        0.82 <= cells["unchanged_speed"] < cells["clean"] < 1
        and cells["clean"] == cells["reset"]
    )
    metrics = room_outlets.summary(study)
    assert metrics["minimum_room_coverage"] == cells["unchanged_speed"]
    assert metrics["minimum_wall_m"] == min(item["wall_m"] for item in ends.values())
    elements = {tag: dict(origin_m=plan["nodes"][tag]["xyz"]) for tag in ends}
    lines = [outlet_plan.line(plan, "T")]

    def first(layer):
        return next(e for e in model if e.dxf.layer == layer)

    if fault == "duty":
        ends["S01A"]["states"]["reset"]["covered_m2"] -= 1
    if fault == "gap":
        first("H-GAP").translate(40, 25, 0)
    if fault == "hatch":
        first("H-HATCH").translate(5200, 0, 0)
    if fault == "centre":
        elements["S01A"]["origin_m"] = [0.1, 1, 2]
    if fault == "wall":
        first("A-WALL").translate(20, 0, 0)
    if fault == "table":
        next(
            e for e in model.query("TEXT") if e.dxf.text == lines[0][-1]
        ).dxf.text = "wrong"
    if fault == "extra_row":
        row = next(e for e in model.query("TEXT") if e.dxf.text == lines[0][-1])
        for item in list(model.query("TEXT")):
            if item.dxf.layer == "H-NOTE" and item.dxf.insert.y == row.dxf.insert.y:
                copy = item.copy().translate(0, -450, 0)
                if item.dxf.text == "S01A":
                    copy.dxf.text = "NO MARK"
                model.add_entity(copy)
    if fault == "cell":
        first("H-ZONE").translate(10, 0, 0)
    if fault == "symbol":
        model.delete_entity(first("H-SUPPLY"))
    if fault == "displaced":
        next(e for e in model.query("TEXT") if e.dxf.text == "S01A").translate(
            180, 0, 0
        )
    if fault == "leader":
        [e for e in model.query("TEXT") if e.dxf.text == "S01A"][-1].translate(
            180, 0, 0
        )
    if fault == "observation":
        ends["S01A"]["wall_m"] = 0.0

    def run():
        actual = reader.check(
            spec["supply_outlets"]["plan_limits"],
            "T",
            outline,
            review.regions,
            ends,
            elements,
            lines.remove,
            plan["room_numbers"]["T"],
        )
        reader.verify({} if fault == "omit" else {name: cad}, {"T": actual}, elements)

    if fault:
        with pytest.raises(ValueError):
            run()
    else:
        run()
        assert not lines


def coverage_issue(before):
    def end(area, normal, low):
        return dict(
            assigned_m2=area,
            states={
                phase: dict(covered_m2=v)
                for phase, v in (
                    ("clean", normal),
                    ("unchanged_speed", low),
                    ("reset", normal),
                )
            },
        )

    common = dict(outlets={"Fixed": end(4, 4, 4)})
    outlets = (
        {"S1": end(10, 9.9, 9.7)}
        if before
        else {"S1": end(6, 5.4, 5.0), "S2": end(4, 4, 3.5)}
    )
    layout = dict(
        brief=dict(
            supply_outlets=dict(plan_limits=dict(min_coverage=0.82, min_wall_m=0.3))
        ),
        issued={"office": dict(outlets=outlets), "held": common},
    )
    return dict(
        ifc_sha256="a" * 64,
        design_sha256="b" * 64,
        room_layout=layout,
        room_numbers=dict(office="101", held="102"),
    )


@pytest.mark.parametrize(
    "fault",
    [
        "",
        "removed",
        "summary",
        "tag",
        "basis",
        "area",
        "below",
        "table",
        "duplicate",
        "threshold",
    ],
)
def test_review_coverage_loss_despite_passing_minimum(tmp_path, monkeypatch, fault):
    from copy import deepcopy
    from pypdf import PdfReader
    from bsa.plant import routed_report

    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_outlet_plan as reader

    a, b = coverage_issue(True), coverage_issue(False)
    before = deepcopy(a)
    requested = {"office"}
    current = b["room_layout"]
    end = current["issued"]["office"]["outlets"]["S1"]
    if fault == "basis":
        current["brief"]["supply_outlets"]["plan_limits"]["min_coverage"] = 0.6
    if fault == "area":
        end["assigned_m2"] += 1
    if fault == "below":
        end["states"]["unchanged_speed"]["covered_m2"] = 4.5
    if fault in {"basis", "area", "below"}:
        with pytest.raises(ValueError):
            outlet_plan.changes(a, b, requested)
        with pytest.raises(ValueError):
            reader.change([a, b], requested, {}, {}, [])
        return
    data = outlet_plan.changes(a, b, requested)
    assert data == outlet_plan.changes(a, b, {})
    assert a == before and data["declined_rooms"] == ["office"]
    assert set(data["rooms"]) == {"office"}
    room = data["rooms"]["office"]
    assert room["before"] == ["S1"] and room["after"] == ["S1", "S2"]
    pre = room["states"]["unchanged_speed"]
    assert pre["delta_pp"] == pytest.approx(-12)
    assert pre["after_gap_m2"] == pytest.approx(1.5)
    assert (
        pre["after"] > data["minimum"]
        and pre["declined"]
        and not data["field_verified"]
    )
    path = tmp_path / "review.pdf"
    book = routed_report.Book(path, b)
    outlet_plan.change_rows(book, b, data)
    assert book.finish() == 1
    lines = PdfReader(path).pages[0].extract_text().splitlines()
    assert "85.0%" in lines
    link = dict(supply_coverage_change=data)
    delta = deepcopy(link)
    if fault == "removed":
        delta.clear()
    if fault == "summary":
        data["declined_rooms"].clear()
        delta = link
    if fault == "tag":
        room["after"].pop()
        delta = link
    if fault == "table":
        lines[lines.index("85.0%")] = "95.0%"
    if fault == "threshold":
        lines = [v.replace("82.0%", "75.0%") for v in lines]
    if fault == "duplicate":
        lines += lines
    if fault:
        with pytest.raises(ValueError):
            reader.change([a, b], requested, link, delta, lines)
    else:
        assert reader.change([a, b], requested, link, delta, lines) == dict(
            data, printed=True
        )
        assert reader.change([a, b], requested, {}, {}, []) == dict(data, printed=False)
        assert outlet_plan.changes(b, a, requested)["declined_rooms"] == []
        assert outlet_plan.changes(b, b, {})["rooms"] == {}
        assert outlet_plan.changes({}, {}, {}) is None
