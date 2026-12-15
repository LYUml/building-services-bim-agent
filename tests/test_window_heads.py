"""A window between the only two jambs, with a surveyed header above it."""

import math

import pytest
import shapely as sh

from bsa.split_system import facade, geometry, window_heads

ROOM = dict(
    floor="L",
    key="Z008",
    z=0,
    h=2.6,
    edges=[dict(out=True, a=[0, 0], b=[2, 0], length=2)],
)
HEAD = dict(source="Trial geometry only", basis="assumption", min_gap_m=0.02)
CFG = dict(
    window_head_study=HEAD,
    whole_window=True,
    all_storeys=True,
    drain_grade=0.012,
    setout_tolerance_m=0.02,
    back_from_inner_face_m=0.9,
    air_break_m=0.67,
    access_side_m=0.35,
    discharge_m=1.0,
)
CONTEXT = dict(
    bodies=[], pending=[], window_hosts={"w": "host"}, constant_walls=["host"]
)
SIZE = [0.765, 0.285, 0.55]
WALL = dict(
    id="host-1",
    kind="WALL",
    category="separator",
    floor="L",
    z=0.0,
    h=2.9,
    p=sh.box(0, -0.28, 2, 0),
    guid="host",
)
WINDOW = dict(
    id="open",
    kind="WINDOW",
    category="opening",
    floor="L",
    z=1.0,
    h=1.2,
    p=sh.box(0.25, -0.28, 1.75, 0),
    guid="w",
    geometry_guid="void",
    section="void",
)
SLOT = dict(anchor=[1, 0], along=[1, 0], angle=0, setback_m=1.6)


def grid(cfg=CFG, window=WINDOW, context=CONTEXT):
    scene = geometry.geo([WALL, window], context)
    return geometry.piers(ROOM, scene, {"split": cfg})


def original(context=CONTEXT):
    return facade.Survey({"L": [WALL, WINDOW]}, context)


def review(survey, drain=2.29):
    return survey.check(ROOM, SLOT, CFG, SIZE, 2.20, drain, 2.485)


def test_default_grid_and_unverified_openings_stay_closed():
    assert grid()
    assert not grid({k: v for k, v in CFG.items() if k != "window_head_study"})
    for row in [
        dict(WINDOW, kind=k) for k in ["DOOR", "ENTRANCE_DOOR", "WALL_VOID", "COLUMN"]
    ] + [
        dict(WINDOW, geometry_guid="w"),
        dict(WINDOW, section="body envelope"),
        dict(WINDOW, h=1.231),
        dict(WINDOW, floor="Other"),
    ]:
        assert not grid(window=row)
    assert not grid(context=dict(CONTEXT, constant_walls=[]))
    assert not grid(context=dict(CONTEXT, window_hosts={}))
    with pytest.raises(ValueError, match="obstruction"):
        grid(context=dict(CONTEXT, pending=["Missing beam body"]))


@pytest.mark.parametrize(
    "changed",
    [
        dict(window_head_study=dict(HEAD, source=" ")),
        dict(window_head_study=dict(HEAD, basis="measured")),
        dict(window_head_study=dict(HEAD, min_gap_m=0)),
        dict(window_head_study=dict(HEAD, min_gap_m=math.nan)),
        dict(window_head_study=dict(HEAD, min_gap_m=True)),
        dict(window_head_study=dict(HEAD, drilling=True)),
        dict(drain_grade=0),
        dict(all_storeys=False),
        dict(whole_window=False),
    ],
)
def test_policy(changed):
    with pytest.raises(ValueError):
        grid(dict(CFG, **changed))


def test_as_built_limit_uses_actual_end_plus_tolerance():
    index = original()
    # Ceiling 2.6, indoor outlet 2.31, lowest permissible sleeve 2.22.
    # 30 mm of fall allows 2.5 m with the tolerance included.
    assert index.max_depth(ROOM, SLOT, CFG, 0.45) == pytest.approx(2.26)
    sleeve = review(index, 2.28024)
    item = sleeve["window_heads"]
    assert item["minimum_m"] == pytest.approx(0.02)
    assert not any(
        item[k]
        for k in ("structural_approval", "fire_approval", "installation_verified")
    )
    assert item["openings"][0]["opening_guid"] == "void"
    with pytest.raises(ValueError, match="Window head clearance open"):
        review(index, 2.28)
    with pytest.raises(ValueError, match="Unverified window"):
        review(
            original(
                dict(CONTEXT, window_hosts={"w": "other"}, constant_walls=["other"])
            )
        )


def test_a_shading_device_blocks_the_pipe_even_when_the_room_and_rack_are_clear():
    body = dict(
        id="x81",
        kind="IfcShadingDevice",
        guid="shade",
        z=2.4,
        h=0.3,
        wkt=sh.box(0.85, -0.56, 1.12, -0.30).wkt,
    )
    index = original(dict(CONTEXT, bodies=[body]))
    slots, report = index.axes(ROOM, [SLOT])
    assert slots == [] and report == dict(
        before=1,
        after=0,
        blockers=[dict(id="x81", kind="IfcShadingDevice", guid="shade", axes=1)],
    )
    with pytest.raises(ValueError, match="Obstruction across sleeve x81"):
        review(index)
    # Same plan projection with a higher soffit is clear.
    body["z"] = 2.49
    index = original(dict(CONTEXT, bodies=[body]))
    assert index.axes(ROOM, [SLOT])[0] == [SLOT]
    assert review(index)["window_heads"]["minimum_m"] == pytest.approx(0.02976)


def test_report_requires_measured_window_row():
    result = dict(sleeve=review(original()), setback_m=1.6)
    rooms = {"Z008": result}
    assert (
        window_heads.note("Z008", result)
        == "Z008 Window head gap 29.8 mm / Lintel review required"
    )
    (row,) = window_heads.rows(rooms)
    assert row == [
        "Z008",
        "open",
        "+2.2000",
        "+2.2298",
        "29.8",
        "20.0",
        "assumption",
        "HOLD",
    ]
    printed = " ".join(
        [facade.TITLE, *facade.fields("Z008", result), window_heads.TITLE, *row]
    )
    facade.verify_report(printed, rooms)
    with pytest.raises(ValueError, match="Window head report"):
        facade.verify_report(printed.replace("29.8", "30.0"), rooms)
