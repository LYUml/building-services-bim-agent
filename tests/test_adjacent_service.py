"""IFC service transit and actual clear wall probes, in survey metres."""

import math

import pytest
import shapely as sh
from shapely.affinity import rotate

from bsa.split_system import facade, geometry, installation, intake, joint, transit


def test_section_preview_moves_only_the_overlapping_tag(tmp_path):
    from bsa import drawing_document
    from bsa.split_system import labels

    base = dict(source="Test section", classification="design_target")
    items = [
        dict(
            **base,
            id="edge",
            kind="line",
            layer="H-UNIT",
            start=[2400, 6700],
            end=[2400, 8100],
        ),
        *[
            dict(
                **base,
                id=tag,
                kind="text",
                text=tag,
                layer="H-TEXT",
                insert=[x, 7420],
                height=217.5,
                rotation=0,
                emphasis="bold",
            )
            for tag, x in [("U012", 2080), ("U009", 6100)]
        ],
    ]
    sheet = dict(
        paper="A1",
        scale=75,
        title="Service cut",
        number="M-501",
        typeface="sans",
        window=[0, 0, 62700, 44100],
        reference_length=3750,
    )
    doc = dict(
        schema="bsa.drawing-document/1",
        source="Fixture",
        units="mm",
        layers={item["layer"]: dict(color=7, lineweight=25) for item in items},
        blocks={},
        entities=items,
        sheet=sheet,
    )
    with pytest.raises(ValueError, match="U012"):
        labels.section_tags(doc, {"U012": [2080, 7420]})
    fixed = labels.section_tags(doc, {"U012": [2080, 6100], "U009": [6100, 6100]})
    assert fixed["entities"][1]["insert"] == [2080, 6100]
    assert fixed["entities"][2]["insert"] == [6100, 7420]
    model, _ = drawing_document.author(fixed)
    model.saveas(tmp_path / "cut.dxf")
    assert labels.verify_export(tmp_path / "cut.dxf", sheet, ["U012", "U009"]) == 2


def case(angle=0):
    brief = dict(
        split=dict(
            adjacent_service=dict(
                basis="assumption", source="Trial", via_uses=["OFFICE"], max_depth_m=8
            ),
            whole_window=True,
            all_storeys=True,
            drain_grade=0.012,
        ),
        limits=dict(free_m=2.1),
    )
    angle_rad = math.radians(angle)
    slot = dict(
        anchor=[0, 0],
        along=[math.cos(angle_rad), math.sin(angle_rad)],
        angle=0,
        setback_m=1,
    )
    source = dict(floor="level", z=0, h=2.8)
    room = dict(**source, key="Z011", id="a11", kind="LOUNGE")
    via = dict(**source, key="Z012", id="a12", kind="OFFICE")
    wall = dict(**source, id="s71", guid="G", kind="WALL", category="separator")
    rows = []
    for elem, poly in [
        (room, sh.box(-2, 3.12, 2, 9)),
        (via, sh.box(-2, 0, 2, 3)),
        (wall, sh.box(-2, 3, 2, 3.12)),
    ]:
        p = rotate(poly, angle, origin=(0, 0))
        if elem is not wall:
            elem["wkt"] = sh.to_wkt(p, rounding_precision=12)
        rows.append(dict({"category": "area"}, **elem, p=p))
    return room, via, slot, rows, brief


def survey(rows, **kwargs):
    context = dict(bodies=[], pending=[], constant_walls=["G"])
    context.update(kwargs)
    return facade.Survey({"level": rows}, context)


def clear_case(angle=0):
    room, via, slot, rows, b = case(angle)
    index = survey(rows)
    slot["transit"] = transit.crossing(room, via, slot, index, b)
    obs = [0.43, 0.345, 0, 0.12, 0.12, 0.12, 0.12, 0, 0, 0, 0]
    items = {}
    for kind, offset, rise in [
        ("C", 0.15, 2.2),
        ("L", -0.15, 2.425),
        ("G", -0.015, 2.425),
    ]:
        items[kind + "011"] = dict(
            start=geometry.at(slot["anchor"], slot["along"], -5, offset)
            + [rise + (0.072 if kind == "C" else 0)],
            end=geometry.at(slot["anchor"], slot["along"], 1, offset) + [rise],
            od_mm=26,
        )
    return room, [room, via], slot, index, b, items, obs


@pytest.mark.parametrize("angle", [0, 38, -73, 90, 180])
def test_crossing_and_independent_pipe_check(angle):
    args = clear_case(angle)
    room, rooms, slot, idx, b, items, obs = args
    result = transit.verify(*args)
    assert result["near_m"] == pytest.approx(3)
    assert result["far_m"] == pytest.approx(3.12)
    assert not result["approved"]
    slots = intake.stations(room, geometry.geo(idx.items), b, slots=[slot])
    assert len(slots) == 1
    assert all(3.12 < a < c <= 8 for _, a, c in slots[0]["depths"])
    level = dict(
        objects=dict(
            WALL=[dict(rings=[list(idx.items[-1]["p"].exterior.coords)], z=0, h=2.8)]
        )
    )
    cuts = []
    transit.register(level, cuts, slot, *result["band_m"], room["key"])
    installation.cut_clearances(level, cuts)
    assert level["service_openings"][0]["centre_m"] == result["centre_m"]
    volume = sum(
        q["h"] * sh.Polygon(*q["rings"]).area for q in level["objects"]["WALL"]
    )
    assert volume == pytest.approx(0.12 * 4 * 2.8 - 0.12 * 0.43 * 0.345)


@pytest.mark.parametrize(
    "field,value",
    [
        ("source", ""),
        ("basis", "guessed"),
        ("via_uses", []),
        ("via_uses", "OFFICE"),
        ("via_uses", ["OFFICE"] * 2),
        ("max_depth_m", math.nan),
        ("max_depth_m", False),
    ],
)
def test_explicit_authority(field, value):
    *_, b = case()
    cfg = b["split"]
    cfg["adjacent_service"][field] = value
    with pytest.raises(ValueError, match="adjacent service"):
        transit.policy(cfg)


def test_no_inferred_permission_or_depth():
    room, via, slot, rows, b = case()
    index = survey(rows)
    cfg = b["split"]
    for obj in [
        dict(via, kind="OTHER"),
        dict(via, floor="elsewhere"),
        dict(via, h=2.65),
    ]:
        assert not transit.crossing(room, obj, slot, index, b)
    assert not transit.crossing(room, via, slot, survey(rows, constant_walls=[]), b)
    assert not transit.crossing(
        room, via, slot, survey(rows, pending=["unreadable"]), b
    )
    cfg["adjacent_service"]["max_depth_m"] = 3.05
    assert not transit.crossing(room, via, slot, index, b)
    del cfg["adjacent_service"]
    assert not transit.crossing(room, via, slot, index, b)


@pytest.mark.parametrize(
    "damage", ["window", "column", "third", "recess", "short", "perforation", "gap"]
)
def test_whole_crossing_band(damage):
    room, via, slot, rows, b = case()
    if damage in ["window", "column", "third"]:
        p = sh.box(0.203, 2, 0.32, 3.06)
        rows.append(
            dict(
                rows[1],
                id="new",
                p=p,
                kind=damage.upper(),
                category="area" if damage == "third" else "opening",
            )
        )
    elif damage == "recess":
        rows[-1]["p"] = rows[-1]["p"].difference(sh.box(0.205, 3, 0.25, 3.07))
    elif damage == "perforation":
        rows[-1]["p"] = rows[-1]["p"].difference(sh.box(0.13, 3.02, 0.17, 3.04))
    elif damage == "short":
        rows[-1]["h"] = 2.65
    else:
        via["wkt"] = sh.box(-2, 0, 2, 2.89).wkt
    assert transit.crossing(room, via, slot, survey(rows), b) is None


@pytest.mark.parametrize("probe", range(11))
def test_stale_width_or_height_obstruction_or_missing_return(probe):
    args = clear_case()
    args[-1][probe] += 0.002
    with pytest.raises(ValueError, match="Reopened partition"):
        transit.verify(*args)


@pytest.mark.parametrize("kind", list("CLG"))
def test_crossing_rejects_missing_and_displaced_service(kind):
    args = clear_case()
    pipe = args[-2][kind + "011"]
    pipe["start"][1] = 2.95
    with pytest.raises(ValueError, match="Missing partition crossing"):
        transit.verify(*args)
    pipe["start"][1] = 5
    pipe["end"][0] = 2
    with pytest.raises(ValueError, match="outside partition"):
        transit.verify(*args)


def test_joint_reservation_counts_indoor_pipe_conflict():
    *_, slot, idx, b, n, readings = clear_case()
    job = dict(reservation=list(sh.box(-1, -2, 1, -0.8).exterior.coords))
    plan = transit.envelope(slot, job, 6, 1.72, 1.3, 0.02)
    crossing, space = [
        dict(footprint=sh.box(x, 1, x + 0.1, 1.1)) for x in (0.219, 0.221)
    ]
    assert list(joint.conflicts([[dict(footprint=plan)], [crossing, space]])) == [
        (0, 1)
    ]
