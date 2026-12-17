"""Synthetic indoor service room with grade, casing and wall return checks."""

import math
import pytest
import shapely as sh
from shapely.affinity import rotate
from bsa.plant import room_layout, routed_sleeves, room_reselection
from test_room_outdoor import inputs
from test_room_layout import compile_rooms, PIN
from test_room_reselection import run, readback


def case(angle=0):
    data, spec = inputs(angle)
    spec.pop("ventilation")
    spec["service"] = room_layout.SCOPE

    def line(n, b, d, i, x):
        return dict(nominal_mm=n, bore_mm=b, od_mm=d, insulation_mm=i, offset_m=x)

    note = dict(basis="assumption", source="Synthetic equipment and pipe sizes.")
    spec["plant"] = {
        "101": dict(
            compatible=[u["selection"] for u in spec["units"]],
            cooling_w=2900,
            heating_w=2700,
            dx=dict(
                **note,
                selection="Test external",
                size=[0.6, 0.6, 0.55],
                access_m=0.22,
                runs_m=[1.2, 3, 4.2, 5],
                minimum_m=2,
                maximum_m=5,
                L=line(9.52, 7.92, 9.52, 10, -0.22),
                G=line(15.88, 14.28, 15.88, 15, -0.05),
            ),
            drain=dict(
                **note,
                selection="Proposal",
                size=[0.14, 0.14, 0.2],
                access_m=0.09,
                runs_m=[0.8, 3.4, 3.8],
                grade=0.0125,
                boundary="trapped_outlet_to_proposed_air_break",
                manning_n=0.011,
                density_kg_m3=1000,
                latent_j_kg=2450000,
                C=line(25, 24, 32, 6, 0.22),
            ),
        )
    }
    return data, spec


def crossing(angle=0):
    def point(x, z):
        return [*rotate(sh.Point(x, 2), angle, origin=(0, 0)).coords[0], z]

    room = dict(
        key="Q",
        p=rotate(sh.box(0, 0, 4, 5), angle, origin=(0, 0)),
        z=0,
        h=3,
        exposure={
            "faces": [dict(wall="abc", mark="s4", role="exposed", opposite="EXTERNAL")]
        },
    )
    wall = dict(
        id="s4",
        guid="abc",
        kind="WALL",
        z=0,
        h=3,
        p=rotate(sh.box(-0.2, 0, 0, 6), angle, origin=(0, 0)),
    )
    policy = dict(
        clearance_m=0.02, free_m=2.1, opening_head_m=0.05, opening_margin_m=0.035
    )
    line = dict(
        start=point(2, 2.4),
        end=point(-1, 2.3625),
        service="C",
        od_mm=32,
        insulation_mm=6,
        b="end",
    )
    return line, room, wall, policy


@pytest.mark.parametrize("angle", [0, 90, 127, 289.3, -50.1])
def test_swept_gravity_profile_at_wall(angle):
    d, r, w, policy = crossing(angle)
    c = routed_sleeves.sleeve("P", d, r, w, policy)
    assert c["envelope_mm"] == 48
    assert c["centre_m"][2] == pytest.approx(2.4 - 0.0125 * 2.1)
    assert c["opening_m"] == pytest.approx(0.121)
    assert c["depth_m"] == pytest.approx(0.2)
    assert c["approval"] == "required"
    d.update(insulation_mm=20)
    c = routed_sleeves.sleeve("P", d, r, w, policy)
    assert c["opening_m"] == pytest.approx(0.145)


@pytest.mark.parametrize(
    "fault",
    ["inside", "other", "rise", "slope", "headroom", "wrong", "width", "incomplete"],
)
def test_sleeve_cannot_hide_clashes(fault):
    d, r, w, policy = crossing()
    if fault == "inside":
        d["end"][0] = 0.5
    if fault == "other":
        d["end"][1] += 0.005
    if fault == "rise":
        d["end"][2] = 2.401
    if fault == "slope":
        d["service"] = "G"
    if fault == "headroom":
        d["end"][2] = 2.101
    if fault == "wrong":
        w["guid"] = "def"
    if fault == "width":
        w["p"] = sh.box(-0.2, 1.96, 0, 5)
    if fault == "incomplete":
        r["exposure"]["faces"][0]["role"] = "unresolved"
    with pytest.raises(ValueError):
        routed_sleeves.sleeve("P", d, r, w, policy)


def test_inlet_lip_is_in_access_bay():
    line, *_ = crossing()
    equipment = {
        "end": dict(
            size=[0.14, 0.14, 0.2], xyz=[-1.07, 2, 2.3625], angle=0, access_m=0.09
        )
    }
    _, zone, _, _ = next(routed_sleeves.extents(equipment, {"P": line}))
    assert zone.bounds[2] == pytest.approx(
        -1 + 0.09 + 0.024 * math.sin(math.atan(0.0125))
    )


@pytest.mark.parametrize("angle", [0, 28])
def test_solve_and_preserve_approved_face(angle):
    data, spec = case(angle)
    src, plan, study = compile_rooms(data, spec)
    assert len(plan["levels"][0]["air_openings"]) == 3
    assert sorted(v["pipe"] for v in plan["levels"][0]["air_openings"]) == [
        "C",
        "G",
        "L",
    ]
    tag = study["issued"]["101"]["unit"]
    assert any("reason" in t for t in plan["service_design"]["attempts"])
    assert src["services"][tag]["dx"]["passage"] == dict(room="101", wall_guid="b")
    study["brief_sha256"] = PIN
    evidence = readback(plan)
    evidence["services"] = dict(
        items={
            k: dict(pinned=False)
            for k in (*plan["services"]["pipes"], *plan["services"]["equipment"])
        }
    )
    prior = (src, plan, evidence)
    order = dict(
        schema=room_reselection.CHANGE,
        source="Test change",
        previous_sha256="f" * 64,
        loads={"101": dict(spec["loads"]["101"], people=3)},
    )
    after = run(data, prior, order)
    result = room_reselection.compare(prior, *after, order)
    assert result["room_changes"]["101"]["after"]["plant"]["wall"] == "w1"
    next(iter(evidence["services"]["items"].values()))["pinned"] = True
    with pytest.raises(ValueError, match="Pinned"):
        run(data, prior, order)


@pytest.mark.parametrize("fault", ["capacity", "catalogue", "reserved", "nan", "empty"])
def test_reject_unsupported_room_plant(fault):
    data, spec = case()
    cfg = spec["plant"]["101"]
    if fault == "capacity":
        cfg["cooling_w"] = 10
    if fault == "catalogue":
        cfg["compatible"] = ["unknown"]
    if fault == "reserved":
        cfg["dx"]["passage"] = {}
    if fault == "nan":
        cfg["dx"]["G"]["offset_m"] = float("nan")
    if fault == "empty":
        cfg["compatible"] = []
    with pytest.raises(ValueError):
        compile_rooms(data, spec)


def test_openings_need_clear_return():
    d, room, wall, policy = crossing()
    c = routed_sleeves.sleeve("P", d, room, wall, policy)
    with pytest.raises(ValueError, match="return"):
        routed_sleeves.clearance([c, c])


def test_plant_failure_is_visible_even_when_other_fans_were_rejected():
    data, spec = case()
    spec["plant"]["101"]["cooling_w"] = 10
    with pytest.raises(ValueError, match="Plant routing / Check outdoor unit capacity"):
        compile_rooms(data, spec)
