"""Rotation, arbitrarily selected loop starts and overlaid pane projections."""

from dataclasses import replace
from math import cos, dist, radians, sin

import pytest
from bsa.readback.glazing_schedule import measure

from bsa import readback, workspace

EXAMPLES = workspace.ROOT / "examples/model-readback"


@pytest.fixture
def model():
    return readback.read(EXAMPLES / "glazed-office.json")


@pytest.mark.parametrize("angle", (0, 30, 57, 90, 135, 181))
def test_left_edge_tracks_outward_wall_and_offsets_are_signed_to_room(model, angle):
    def turn(p):
        x, y, z = p
        t = radians(angle)
        return (837123.345 + x * cos(t) - y * sin(t), 816711.571 + y * cos(t) + x * sin(t), z + 4.25)

    room = model.spaces[0]
    loop = room.loops_m[0]
    points = tuple(turn(p) for p in reversed(loop[2:] + loop[:2]))
    east, west = model.glazing
    panes = (
        replace(west, sill_center_m=turn((0, 3.125, 1.1))),
        replace(east, sill_center_m=turn((8, 3.125, 1.1))),
    )
    result = measure(replace(model, spaces=(replace(room, loops_m=(points,)),), glazing=panes))
    assert result["panes"] == result["walls"] == 2
    assert result["net_glass_m2"] == pytest.approx(3.84)
    row = result["rooms"][0]
    assert row["floor_m"] == 4.25
    for wall in row["walls"]:
        (pane,) = wall["panes"]
        left, right = (2.325, 2.075) if pane["uid"] == "W-East" else (2.075, 2.325)
        assert (pane["left_m"], pane["right_m"]) == pytest.approx((left, right))
        assert (pane["sill_m"], pane["head_m"], pane["above_m"]) == pytest.approx((1.1, 2.3, 0.7))
        assert dist(wall["start_m"][:2], pane["polygon_m"][0][:2]) == pytest.approx(left)
        assert wall["glass_fraction"] == pytest.approx(1.92 / 18)
        assert wall["gross_m2"] == pytest.approx(18)


def test_wall_register_is_invariant_to_loop_start_and_pane_order(model):
    room = model.spaces[0]
    pts = room.loops_m[0]
    for i in range(len(pts)):
        edited = replace(room, loops_m=(tuple(reversed(pts[i:] + pts[:i])),))
        result = measure(replace(model, spaces=(edited,), glazing=model.glazing[::-1]))
        assert result == measure(model)


def test_unknown_unmeasured_and_contradictory_rooms(model):
    room = model.spaces[0]
    other = replace(room, uid="no-glass", loops_m=())
    result = measure(replace(model, spaces=(room, other)))
    assert result["unmeasured_rooms"] == [other.uid] and len(result["rooms"]) == 1
    with pytest.raises(ValueError, match="no measured"):
        measure(replace(model, glazing=()))
    with pytest.raises(ValueError, match="area"):
        measure(replace(model, spaces=(replace(room, area_m2=50),)))
