"""A single-jet bound is a rejection test. Only a placed layout can pass."""

import json
from pathlib import Path
import math

import numpy as np
import pytest
import shapely as sh

from bsa.roomair import design, native
from bsa.split_system import joint, reach, terminals, performance
from bsa.spatial_review import review


@pytest.fixture
def b():
    book = json.loads(
        (
            Path(__file__).resolve().parents[1] / "benchmarks/low-speed/brief.json"
        ).read_bytes()
    )
    book["ifc"] = {"scope": {}}
    book["split"].pop("terminal_models", None)
    return book


def test_upper_is_safe_for_offsets_voids_and_disconnected_sections():
    rng = np.random.default_rng(917)
    grid = np.indices((20, 35)).T.reshape(-1, 2) * 0.14 + 13.141
    for points in (grid, grid[rng.uniform(size=len(grid)) < 0.62], grid[:, ::-1]):
        for r in (0.07, 0.14, 1.337, 4):
            count = reach.upper(points, r)
            for centre in rng.uniform(13, 17, (35, 2)):
                assert (
                    np.sum(np.linalg.norm(points - centre, axis=1) <= r)
                    <= count
                    <= len(points)
                )
    assert reach.upper([[0, 0], [2, 0], [3, 0], [8, 0]], 1) == 2
    for p, r in (([], 1), ([[1, 0]], 0), ([[1, np.nan]], 1), ([[1, 2]], math.inf)):
        with pytest.raises(ValueError):
            reach.upper(p, r)


def test_minimum_count_screen_and_report(b):
    room = dict(id="test", wkt=sh.box(0, 0, 8.6, 4.4).wkt, h=2.7)
    device = b["devices"][2]
    coords = [4.3, 2.2, 2.58, 2.2]
    row = dict(
        indoor=device[0],
        **design.performance(room, b, device, coords, terminal="TMS24"),
    )
    s = reach.assess(room, row, b)
    assert s["grid_points"] == 2664 and s["required_points"] == 2185
    t = s["options"]["TMRA"]["tests"][0]
    assert t["upper_points"] == 2146 and t["minimum_outlets"] == 2
    assert s["insufficient_single"] == ["TMRA"] and not s["failed_lps"]
    report = {"ZA": s}
    text = reach.TITLE + " " + " ".join(" ".join(v) for v in reach.fields(report))
    reach.verify(text, report)
    with pytest.raises(ValueError, match="coverage"):
        reach.verify(text.replace("2146", "2147"), report)
    row["speed_checks"][0]["t50_m"] += 1
    with pytest.raises(ValueError, match="bound"):
        reach.assess(room, row, b)


def test_inlet_and_neck_limits(b):
    dev = b["devices"][2]
    assert "TMS24" in terminals.models(b)
    terminals.check(b, "TMS24", dev, dict(h=2.7))
    fan = performance.air(dev, 1.72, b, model="TMS24", include_low=True)
    assert fan["path_pa"] == pytest.approx(25.138, abs=0.001)
    assert fan["terminal_nc_upper"] == 24
    assert fan["low_fan"]["loaded"]["lps"] == pytest.approx(207.878, abs=0.001)
    with pytest.raises(ValueError, match="incompatible"):
        terminals.assembly(304.8, name="TMS24")
    with pytest.raises(ValueError, match="height"):
        terminals.check(b, "TMS24", dev, dict(h=2.65))
    b["limits"]["maximum_speed"] = 3.5
    with pytest.raises(ValueError, match="velocity"):
        terminals.check(b, "TMS24", dev, dict(h=2.7))
    b["split"]["terminal_models"] = ["TMRA", "TMS20"]
    with pytest.raises(ValueError, match="scope"):
        terminals.check(b, "TMS24", dev, dict(h=2.7))
    b["tms24"] = dict(terminals.TMS24, rows=[])
    with pytest.raises(ValueError, match="reference"):
        terminals.models(b)


def test_reopened_plate_and_occupied_clear_height():
    a = terminals.assembly(355.6, name="TMS24")
    assert (
        a["module_mm"] == 609.6
        and a["neck_mm"] == 301.625
        and a["plate_gap_mm"] == 13.775
    )

    def solid(w, z1, z2, round_part=False):
        return [
            w,
            w,
            z1,
            z2,
            w**2 * (z2 - z1) * (math.pi / 4 if round_part else 1),
            2 if round_part else 0,
        ]

    solids = [
        solid(603.25, -331.75, -236.5),
        solid(301.625, -236.5, -201.575, True),
        solid(496, -201.575, 208),
        [18, 375.6, -187.8, 187.8, 0, 0],
    ]
    node = dict(size=[0.52, 0.52, 0.44], floor=0, diffuser=a)
    record = dict(mark="S001", xyz=[1, 2, 2.48], rotation=0, diffuser_solids_mm=solids)
    native.check_diffuser(node, record)
    (part,) = review.installed(
        dict(nodes={"S001": node}, ducts={}), {"S001": record}, 0
    )
    assert part.lo[2] == pytest.approx(2.14825)
    assert part.profile.area == pytest.approx(0.6096**2)
    solids[-1][1] = 274
    with pytest.raises(ValueError, match="inlet"):
        native.check_diffuser(node, record)


def test_reject_a_speed_failure_before_minimising_disruption():
    def option(score, failed=False, noise=1, **kw):
        return dict(
            score=score,
            ok=True,
            energy=np.array([noise]) * 1e4,
            footprint=sh.box(0, 0, 1, 1),
            row=dict(speed_checks=[dict(status="fail" if failed else "pass")]),
            **kw,
        )

    unchanged = option(90, True, retained=True)
    panel = option(80, terminal_only=True)
    other = option(88)
    loud = option(91, noise=33)
    chosen, basis = joint.choose([[unchanged, panel, other, loud]], 55, preserve=True)
    assert (
        chosen == [panel]
        and basis["minimum_replacements"] == basis["terminal_only"] == 1
    )
    assert not basis["remaining_speed_checks"]
    assert joint.choose([[unchanged, panel, other, loud]], 55, protect_flow=True)[
        0
    ] == [other]
    still_failed, basis = joint.choose([[unchanged, loud]], 55, preserve=True)
    assert still_failed == [unchanged] and basis["remaining_speed_checks"] == 1


def test_reduced_duty_reselects_when_fixed_flows_pass(b):
    b["split"].pop("low_fan_network")
    assert reach.use_network(b)
    assert not reach.use_network(dict(b, ifc={}))
    assert not reach.use_network(dict(b, split=dict(b["split"], low_fan_network=False)))
    dev = b["devices"][1]
    p = sh.box(0, 0, 5.6, 4.4)
    room = dict(wkt=p.wkt, h=2.7, id="office")
    coords = [2.8, 2.2, 2.8, 0.48]
    results = []
    for name in ("TMS20", "OMNI24"):
        fan = performance.air(dev, 1.72, b, model=name, include_low=True)
        v = reach.duty(room, coords, fan, b)
        results.append(v)
        assert v["field_verified"] is False
        assert v["loaded"] <= v["clean"]
        assert reach.duty(room, [2.8, 2.2, 2.8, 3.92], fan, b) == v
        assert (
            reach.duty(room, coords, dict(low_fan=dict(clean=None, loaded=None)), b)[
                "status"
            ]
            == "Outside"
        )
    original, revised = results
    assert original["status"] == "Check" and revised["status"] == "Model"
    assert original["loaded"] < 0.82 <= revised["loaded"]
    assert fan["path_pa"] == pytest.approx(26.29921, abs=0.0001)
    assert fan["terminal_nc_upper"] == 10
    assert revised["loaded_lps"] == pytest.approx(114.925191)
    summary = {"Z001": dict(options={}, selected="OMNI24", low_duty=revised)}
    body = reach.NETWORK_TITLE + " " + " ".join(next(reach.duties(summary)))
    reach.verify(body, summary)
    with pytest.raises(ValueError, match="reduced-speed"):
        reach.verify(body.replace("114.93", "145.00"), summary)

    def option(status, score, failed=False, **changes):
        return dict(
            score=score,
            ok=True,
            energy=np.array([1.0e4]),
            footprint=p,
            row=dict(
                speed_checks=[dict(status="fail" if failed else "pass")],
                low_duty=dict(status=status),
            ),
            **changes,
        )

    old = option("Check", 92, retained=True)
    replacement = option("Model", 72, terminal_only=True)
    moved = option("Model", 95)
    loses_rated = option("Model", 98, failed=True)
    for choices, preferred, pending in (
        ([old, moved, replacement], replacement, 0),
        ([old, loses_rated], old, 1),
    ):
        (choice,), output = joint.choose([choices], 55, preserve=True)
        assert choice is preferred
        assert (
            output["remaining_network_checks"] == pending
            and not output["remaining_speed_checks"]
        )


def test_omni_above_and_below_ceiling_and_dry_limits(b):
    assert "OMNI24" in terminals.models(b)
    face = terminals.assembly(254, name="OMNI24")
    assert face["above_mm"] == 98.425
    assert face["projection_mm"] == 6.35
    assert face["neck_mm"] == 250.825
    assert face["plate_gap_mm"] == 64.575
    assert not face["plenum_approved"]
    with pytest.raises(ValueError, match="incompatible"):
        terminals.assembly(355.6, name="OMNI24")
    with pytest.raises(ValueError, match="height"):
        terminals.check(b, "OMNI24", b["devices"][1], dict(h=2.62))
    with pytest.raises(ValueError, match="reference"):
        terminals.models(dict(b, omni24=dict(terminals.OMNI24, rows=[])))
    notes = terminals.panel_notes(["TMS24", "OMNI24", "OMNI24"])
    assert len(notes) == 2 and "355.6 mm" in notes[0] and "6.35 mm" in notes[1]
    rows = [dict(terminal="OMNI24", diameter_mm=254)]
    assert terminals.drop_label(rows) == "Supply drop 520 mm"
    assert terminals.drop_label(rows + [{}]) == "Supply drop 440 / 520 mm"


def test_service_panel_notes_clear_the_legend_after_reopen(tmp_path):
    import ezdxf

    path = tmp_path / "readback.dxf"
    names = ["TMS24", "OMNI24"]
    items = {"S01": dict(selection=names[0]), "S02": dict(selection=names[1])}
    sheet = dict(window=[200, 100, 0, 0], scale=40)
    doc = ezdxf.new("R2013")
    for i, text in enumerate(terminals.panel_notes(names)):
        y = terminals.panel_note_y(i)
        assert y - 84 >= 8 and 111 - y >= 9
        note = doc.modelspace().add_text(
            text, dxfattribs=dict(insert=(200 + 472 * 40, 100 + y * 40))
        )
    doc.saveas(path)
    terminals.verify_panel_notes(path, sheet, ["Z01", "Z02"], items)
    note.dxf.insert = (200 + 472 * 40, 100 + 85 * 40)
    doc.saveas(path)
    with pytest.raises(ValueError, match="inlet and neck"):
        terminals.verify_panel_notes(path, sheet, ["Z01", "Z02"], items)
    with pytest.raises(ValueError, match="layout"):
        terminals.panel_note_y(2)
