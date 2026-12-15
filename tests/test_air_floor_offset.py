"""Rigid run translation is driven by adjacency and direction, independent of count."""

from copy import deepcopy
import math
import pytest

from bsa import air_floor_change as change
from test_air_floor_change import project
from test_air_supply_route import full, compare


def offset():
    order, frame = project()
    rows = frame["elements"]
    # A second elbow, short straight and a perpendicular final straight.
    elbow, duct = deepcopy(rows[2:4])
    rows[3]["ports"][1]["peers"] = [[11, 0]]
    rows[4]["ports"][0].update(peers=[[12, 1]], xyz_mm=[700, 600, 1100])
    for i, (row, ends, peers) in enumerate(
        [
            (elbow, [[600, 0, 1100], [700, 100, 1100]], [[3, 1], [12, 0]]),
            (duct, [[700, 100, 1100], [700, 600, 1100]], [[11, 1], [4, 0]]),
        ],
        11,
    ):
        row.update(id=i, uid=str(i), path_mm=ends[::-1])
        for port, xy, pair in zip(row["ports"], ends, peers, strict=True):
            port.update(peers=[pair], xyz_mm=xy)
    rows[:0] = [duct, elbow]
    return order, frame


@pytest.mark.parametrize(
    ("point", "shifted"),
    [
        ([-300, 0, 0], [0, 1, 2]),
        ([0, -300, 0], [0, 1, 2, 3, 11]),
        ([0, 0, 0], [0]),
    ],
)
def test_only_the_group_up_to_the_first_eligible_segment_moves(point, shifted):
    order, frame = offset()
    order["change"]["target_xyz_mm"] = point
    check = change.reconcile(order, frame, True)
    assert check["route"] == [0, 1, 2, 3, 11, 12, 4]
    assert [v["id"] for v in check["correction"]["members"]] == shifted
    assert len([i for i in check["findings"] if i["check"] == "branch_duty"]) == 3
    rows = deepcopy(frame)
    for row in rows["elements"]:
        for p in row["ports"]:
            if row["id"] in shifted or p["peers"][0][0] in shifted:
                p["xyz_mm"][:] = [a + b for a, b in zip(p["xyz_mm"], point)]
        if row["id"] == 0:
            row["path_mm"] = [point]
        row["flow_l_s"] = 50
    assert change.reconcile(order, rows, True)["status"] == "pass"
    result = change.verify_change(frame, rows, check["route"], 0.5)
    assert result["approach_after_mm"] == 500 + math.hypot(*point[:2])
    next(e for e in rows["elements"] if e["id"] == 12)["ports"][1]["xyz_mm"][1] += 2
    with pytest.raises(ValueError, match="departed"):
        change.verify_change(frame, rows, check["route"], 0.5)


def test_restore_zero_without_translation_or_touching_the_upstream_assembly():
    order, frame = offset()
    for row in frame["elements"]:
        row["flow_l_s"] = 0.0
    correction = change.reconcile(order, frame, False)["correction"]
    assert correction == dict(
        members=[dict(uid="0", id=0)], delta_mm=[0, 0, 0], target_l_s=40
    )


@pytest.mark.parametrize(
    "defect", ["cross", "kink", "reverse", "split", "loop", "curve"]
)
def test_disallowed_motion_or_path(defect):
    order, frame = offset()
    rows = {e["id"]: e for e in frame["elements"]}
    if defect == "cross":
        frame["rooms"][0]["loops_mm"].append(
            [[-220, -30, 0], [-120, -30, 0], [-120, 30, 0], [-220, 30, 0]]
        )
    elif defect == "kink":
        order["change"]["target_xyz_mm"] = [-100, -100, 0]
    elif defect == "reverse":
        order["change"]["target_xyz_mm"] = [0, 600, 0]
    elif defect == "split":
        rows[11]["part_type"] = "Tee"
    elif defect == "loop":
        rows[12]["ports"][1]["peers"] = [[2, 0]]
    else:
        rows[3]["path_mm"].append([200, 2, 1100])
    with pytest.raises(ValueError):
        change.reconcile(order, frame, True)


def tilt(frame, rad):
    c, s = math.cos(rad), math.sin(rad)
    frame["elements"][1]["ports"][0]["axes"] = [[c, 0, -s], [0, 1, 0], [s, 0, c]]


def test_inclination_requires_a_bound_on_the_entire_circular_face_and_prior_evidence():
    order, old, new = full()
    for frame in old, new:
        tilt(frame, 0.003)
    with pytest.raises(ValueError, match="normals"):
        compare(order, old, new)
    order["supply_path"].update(existing_round_rim_mm=0.2, rim_basis="test")
    summary = compare(order, old, new)["summary"]
    assert summary["inclined_joints"] == 1 and 0.187 < summary["max_rim_mm"] < 0.188
    tilt(new, 0.0031)
    with pytest.raises(ValueError, match="increased"):
        compare(order, old, new)
    tilt(new, 0.003)
    new["elements"][1]["ports"][0]["xyz_mm"] = [0.1, 0, 100]
    with pytest.raises(ValueError, match="mismatch"):
        compare(order, old, new)


@pytest.mark.parametrize(
    "limit,reason",
    [(0.2, ""), (0.51, "test"), (True, "test"), (0, "test"), (math.nan, "test")],
)
def test_no_implicit_face_tolerance(limit, reason):
    order, old, new = full()
    order["supply_path"].update(existing_round_rim_mm=limit, rim_basis=reason)
    with pytest.raises(ValueError, match="tolerance"):
        compare(order, old, new)
