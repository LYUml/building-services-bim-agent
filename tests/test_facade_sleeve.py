"""Independent skew paths and overhangs for an as-surveyed split installation."""

import math

import pytest
import shapely as sh

from bsa.split_system import facade, geometry


ROOM = dict(key="Z001", floor="L1", z=0.0, h=3.0)
BAY = dict(anchor=[0.0, 0.0], along=[1.0, 0.0], angle=0, setback_m=1.8)
SIZE = [0.765, 0.285, 0.55]
CFG = dict(
    discharge_m=1,
    access_side_m=0.35,
    back_from_inner_face_m=0.90,
    air_break_m=0.67,
    condenser_drop_m=0.4,
    drain_grade=0.02,
    setout_tolerance_m=0.02,
)
WALL = sh.box(-2, -0.30, 2, 0)


def source(p=WALL, kind="WALL", z=0, height=3, key="host", floor="L1"):
    return dict(
        p=p,
        id=key,
        floor=floor,
        category="opening" if kind == "WINDOW" else "separator",
        kind=kind,
        z=z,
        h=height,
    )


def checked(survey, slot=BAY):
    return survey.check(ROOM, slot, CFG, SIZE, 2.60, 2.68, 2.885)


@pytest.mark.parametrize("angle", [-25, 0, 20])
def test_skew_paths(angle):
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    bay = dict(BAY, along=[c, s], angle=angle)
    a = checked(facade.Survey({"L1": [source()]}), bay)
    assert [a["shortest_m"], a["longest_m"]] == pytest.approx([0.3 / c] * 2, abs=1e-6)
    assert a["band_m"] == pytest.approx([2.6196, 2.885])
    assert a["host_ids"] == ["host"]
    assert facade.sleeve(bay).area == pytest.approx(0.43 * 0.82)


@pytest.mark.parametrize(
    "notch",
    [
        sh.box(0.18, -0.23, 0.20, -0.14),  # tiny enclosed gap
        sh.box(-0.3, -0.33, -0.209, -0.045),  # thin jamb only at one edge
        sh.box(0.191, -0.23, 0.35, -0.14),  # second crossing
        sh.box(-0.35, -0.50, -0.211, 0.05),  # partial width
    ],
)
def test_centreline_can_hide_a_missed_jamb(notch):
    wall = WALL.difference(notch)
    ray = sh.LineString([[0, 0], [0, -0.7]])
    assert ray.intersection(wall).length == pytest.approx(0.30)
    with pytest.raises(ValueError, match="sleeve|Sleeve"):
        checked(facade.Survey({"L1": [source(wall)]}))


def test_complete_height_and_tolerance_include_the_lower_sliver():
    wall = source(z=2.620)
    hi = source(z=2.70, height=0.2, key="lintel", p=sh.box(-2, -0.2, 2, 0))
    wall["h"] = 0.080
    indexed = facade.Survey({"L1": [wall, hi]})
    with pytest.raises(ValueError, match="continuous wall"):
        checked(indexed)
    wall.update(z=2.619, h=0.081)
    r = checked(facade.Survey({"L1": [hi, wall]}))
    assert r["host_ids"] == ["host", "lintel"]
    assert r["shortest_m"] == pytest.approx(0.20)
    assert r["longest_m"] == pytest.approx(0.30)


def test_adjacent_storey_overhang_changes_setback_without_renumbering():
    obj = source(
        sh.box(-0.1, -2.55, 0.1, -2.45), "COLUMN", 2.74, 0.75, "overhang", "L2"
    )
    survey = facade.Survey({"L1": [source()], "L2": [obj]})
    with pytest.raises(ValueError, match="O001 intersects overhang"):
        checked(survey)
    assert survey.racks(ROOM, BAY, CFG, dict(size_mm=[765, 285, 550]), [0.9, 1.8]) == [
        0.9
    ]
    assert checked(survey, dict(BAY, setback_m=0.9))["storeys_checked"] == 2
    # The identical plan position is clear above the reservation.
    obj["z"] = 2.8751
    assert (
        checked(facade.Survey({"L1": [source()], "L2": [obj]}))["storeys_checked"] == 2
    )


def test_opening_crosses_sleeve_on_adjacent_level():
    obj = source(
        sh.box(0.19, -0.15, 0.2, -0.11), "WINDOW", 2.74, 0.75, "clerestory", "L2"
    )
    with pytest.raises(ValueError, match="clerestory"):
        checked(facade.Survey({"L1": [source()], "L2": [obj]}))


def test_receiver_reservation_below_outdoor_unit():
    obj = source(
        sh.box(0.1, -0.69, 0.12, -0.68), "COLUMN", 2.65, 0.025, "drain-obstacle", "L2"
    )
    assert not facade.reservation(BAY, SIZE, CFG).intersects(obj["p"])
    with pytest.raises(ValueError, match="T001 intersects drain-obstacle"):
        checked(facade.Survey({"L1": [source()], "L2": [obj]}))


def test_an_obstruction_outside_axis_box_is_clear():
    d = math.radians(20)
    slot = dict(BAY, along=[math.cos(d), math.sin(d)], angle=20)
    outline = facade.reservation(slot, SIZE, CFG)
    corner = sh.Point(geometry.at(slot["anchor"], slot["along"], 1.82, 0.85)).buffer(
        0.02
    )
    assert outline.envelope.covers(corner)
    assert outline.disjoint(corner)
    item = source(corner, "COLUMN", 2.7, 0.1, "next", "L2")
    checked(facade.Survey({"L1": [source()], "L2": [item]}))


def test_stale_report_column_or_duplicate_is_rejected():
    rooms = {
        "Z001": dict(sleeve=checked(facade.Survey({"L1": [source()]})), setback_m=1.8)
    }
    row = "Z001 host 1 +2.620 +2.885 300 300 1.800"
    text = facade.TITLE + "\n" + row
    facade.verify_report(text, rooms)
    for mutant in (
        text.replace("300 300", "300 299"),
        text.replace("1.800", "0.900"),
        text + "\n" + row,
    ):
        with pytest.raises(ValueError, match="Z001"):
            facade.verify_report(mutant, rooms)


def test_dwg_export_requires_the_matching_row_and_setback(tmp_path):
    import ezdxf

    dxf = ezdxf.new()
    layout = dxf.modelspace()
    label = "PLAN / U001 to O001 / Setback 1.800 m / Wall path max 300 mm"
    obj = layout.add_text(label, dxfattribs={"insert": (580, 1240)})
    path = tmp_path / "source-export.dxf"
    rooms = {
        "Z001": dict(sleeve=checked(facade.Survey({"L1": [source()]})), setback_m=1.8)
    }

    def verify():
        dxf.saveas(path)
        facade.verify_sheet(
            path, dict(window=[100, 200], scale=2), dict(rooms=[ROOM]), rooms
        )

    verify()
    for bad in ("0.900", "1.801"):
        obj.dxf.text = label.replace("1.800", bad)
        with pytest.raises(ValueError, match="Z001"):
            verify()
    obj.dxf.text = label
    obj.dxf.insert = (580, 884)
    with pytest.raises(ValueError, match="Z001"):
        verify()


def test_native_plot_rejects_a_heading_printed_over_the_terminal(tmp_path):
    pdf = pytest.importorskip("pymupdf")
    rooms = {"Z001": {"air": {"terminal": "TMS20"}}}
    level = dict(rooms=[ROOM])
    path = tmp_path / "Drawing.pdf"
    for gap in (4, -17):
        with pdf.open() as doc:
            page = doc.new_page()
            msg = "PLAN / U001 to O001 / Setback 1.800 m / Wall path max 528 mm"
            page.insert_text((25, 70), msg)
            x = 25 + pdf.get_text_length(msg) + gap * 72 / 25.4
            page.insert_text((x, 70), "S001 TMS20")
            doc.save(path)
        if gap > 0:
            assert facade.verify_plot(path, level, rooms)["Z001"] == pytest.approx(
                gap, abs=0.01
            )
        else:
            with pytest.raises(ValueError, match="Z001"):
                facade.verify_plot(path, level, rooms)
