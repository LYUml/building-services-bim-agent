"""Keep ISO coordinates, project allowances and manufacturer constraints independent."""

import json
from dataclasses import replace
from math import sqrt

import pytest
from bsa.dwelling_delivery import mounting
from bsa.readback.codec import load_json
from bsa.readback.section_plane import Plane
from bsa.sheet_templates import Register
from shapely import Polygon, box

from bsa import workspace
from bsa.roomair import installation
from bsa.roomair.installation import catalogue, fit
from bsa.roomair.optimization import planning
from bsa.roomair.projection import audit, storeys


@pytest.fixture
def measured():
    m = load_json(workspace.ROOT / "examples/optimization/dwelling.json")
    brief = load_json(workspace.ROOT / "benchmarks/roomair/brief.json")
    _, plan = planning.plan(m, brief, 0)
    (level,) = storeys(m, brief, plan, frame="enu")
    checks = audit.check(level, level.model, brief)
    return level, brief, checks


def test_section_oblique_and_reentrant_walls():
    plane = Plane.through((2, 2, 0), (4, 4, 0))
    assert plane.xy(sqrt(2), 0) == pytest.approx((3, 3))
    assert plane.project((1, 3)) == pytest.approx((0, sqrt(2)))
    assert plane.containing(box(0, 0, 4, 4), -0.5, 0.8) == pytest.approx((-2 * sqrt(2), 2 * sqrt(2)))
    room = Polygon([(0, 0), (4, 0), (4, 4), (0, 4)], holes=[box(1, 1, 3, 3).exterior.coords])
    assert len(plane.spans(room)) == 2
    with pytest.raises(ValueError, match="opening"):
        plane.containing(room, -2, 2)
    with pytest.raises(ValueError):
        Plane.through((2, 2, 1), (2, 2, 2))


def test_catalogue_dimensions_and_hold_do_not_overwrite_energy(measured):
    level, brief, paths = measured
    data = installation.check(level, level.model, paths, brief)
    assert not paths["failures"] and data["status"] == "hold"
    assert data == json.loads(json.dumps(data, allow_nan=False))
    for result in data["units"].values():
        m = result["mounting"]
        assert m["upper_bound_mm"] == 2380 and m["margin_mm"] == -120
        unit = result["casing"]
        assert (unit["centred_base_margin_mm"], unit["minimum_soffit_mm"]) == (-220, 2720)
        assert unit["translated_box_above_room_mm"] == 220
        assert unit["lateral_space_each_mm"] == 75 and unit["transition_space_each_mm"] == 140
        assert unit["minimum_soffit_excess_mm"] == 120 and not unit["overhead_verified"]
        plate = result["diffuser"]
        assert plate["opening_margin_each_mm"] == 6 and plate["face_overhang_each_mm"] == 25.75
        assert plate["open_clear_mm"] == 2102.85 and plate["open_free_margin_mm"] == 2.85
        assert plate["neck_to_inlet_invert_mm"] == 26.325
        assert not plate["plenum_verified"]
        assert "face_extends_beyond_allocation" in result["review"]
        assert set(result["holds"]) == {"below_minimum_unit_height", "no_fit_within_modelled_height"}
        assert result["fan"]["available_pa"] == pytest.approx(39.85)
        view = result["section"]
        assert view["terminal_centres_m"] == pytest.approx(1.72, abs=1e-6)
        assert view["context"]
        assert set(view["items"]) == {"intake", "return_air", "unit", "supply", "outlet"}
        assert view["room_x_m"][0] < 0 < view["room_x_m"][1]
    direct = mounting.assemble(level, {"ifc": data, "dxf": data}, "ifc")
    assert direct["height_failures"] == ["Z001", "Z002"] and not direct["decision_disagreements"]
    assert mounting.collect([direct], legacy=True)["summary"]["file"] is None
    assert mounting.collect([direct], legacy=False)["summary"]["file"] == "installation.json"


def test_control_side_obstruction_remains_a_separate_issue(measured):
    from bsa.roomair.projection.building import parts

    level, brief, paths = measured
    unit = next(e for e in level.model.elements if e.uid == "U001")
    frame = Plane(unit.origin_m[:2], unit.box.x_axis[:2])
    posts = [
        dict(
            id=f"col{i}",
            category="column",
            kind="COLUMN",
            z=0,
            h=2.6,
            p=frame.rect(-0.08, 0.08, 0.54 * s, 0.60 * s),
        )
        for i, s in enumerate([-1, 1])
    ]
    altered = replace(level.model, architecture=(*level.model.architecture, *parts(posts)))
    report = installation.check(level, altered, paths, brief)
    assert "both_service_sides_obstructed" in report["units"]["Z001"]["holds"]
    baseline = installation.check(level, level.model, paths, brief)
    assert mounting.assemble(level, {"a": baseline, "b": report}, "a")["decision_disagreements"] == ["b"]


def test_unsupported_product_remains_pending_and_no_fan_curve_extrapolation():
    assert catalogue.plate("other", 254) is None and catalogue.plate("TMRA", 250) is None
    assert catalogue.casing("different") is None
    assert catalogue.casing("FDXM60F9")["width_mm"] == 1150
    assert catalogue.plate("TMRA", 355.6)["opening_mm"] == 711.2
    assert catalogue.fan("FDXM25F9", "RXM25R9", 0.01, 20) is None
    assert catalogue.fan("FDXM25F9", "unbound", 133, 20) is None
    pending = fit.findings({"status": "review"}, None, None, None)
    assert pending["status"] == "review" and not pending["holds"]


def test_cannot_present_a_hold_as_release_in_sheet_register():
    doc = dict(schema="bsa.plan-sheet/1", frame="ENU", drawing_no="M-101")
    assert Register.parse(doc, "ENU").hold == ""
    assert Register.parse(dict(doc, hold="installation"), "ENU").hold == "installation"
    with pytest.raises(ValueError):
        Register.parse(dict(doc, hold="approved"), "ENU")
