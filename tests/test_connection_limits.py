"""Small independent checks of what can be proved without generating any routes."""

from itertools import product
from random import Random
from types import SimpleNamespace

import pytest

from bsa.mep_design.connection_limits import assess


def _box(uid, room, x):
    return dict(id=uid, room=room, node="n-" + uid,
                box_min_m=[x, 0, 0], box_max_m=[x + 1, 1, 1])


def _grid(source_x, **rooms):
    sources = {f"s{i}": _box(f"s{i}", "lobby" + str(i), x) for i, x in enumerate(source_x)}
    outlets = {key: [f"{key}-{i}" for i in range(len(xs))] for key, xs in rooms.items()}
    terminals = {uid: _box(uid, key, x) for key, xs in rooms.items()
                 for uid, x in zip(outlets[key], xs, strict=True)}
    return SimpleNamespace(sources=sources, outlets=outlets, terminals=terminals)


def _levels():
    return dict(air={"A": _grid([0, 10], r1=[20], r2=[30])},
                water={"W": _grid([0], r2=[40])},
                power={"E": _grid([5], r1=[21.04], r2=[33])})


def test_one_source_each_and_one_terminal_in_every_served_room():
    levels = _levels()
    result = assess(levels, [0.04, 0.04000005, 0.04000011])
    row, = result["planes"]
    feeds, dry, wet = row["groups"]
    assert feeds["tested"] == 2 and feeds["without_overlap"] == 1
    assert feeds["witness"]["A/s1"]["room"] == "lobby1"
    assert feeds["upper_m"] == 4
    assert dry["limiting"] == ["A/r1-0", "E/r1-0"] and len(dry["witness"]) == 2
    assert len(wet["witness"]) == 3 and wet["upper_m"] == 2
    assert row["limiting_groups"] == [1]
    assert result["upper_m"] == pytest.approx(0.04)
    assert [v["not_ruled_out"] for v in result["checks"]] == [[0], [0], []]
    assert not result["design_accepted"]
    levels["air"]["A"].sources["s1"]["box_min_m"][0] = 777
    assert feeds["witness"]["A/s1"]["box_min_m"][0] == 10


def test_plane_cannot_change_between_rooms():
    levels = _levels()
    # E1 clashes only in r1. E2 clashes only in r2. Two distinct rooms
    # each have a solution but there is no single power layer for both.
    levels["power"] = {"E2": _grid([5], r1=[24], r2=[30]),
                       "E1": _grid([5], r1=[20], r2=[34])}
    result = assess(levels, [0])
    assert result["upper_m"] is None
    assert [v["limiting_groups"] for v in result["planes"]] == [[1], [2]]
    assert result["checks"][0]["status"] == "excluded_by_reserved_connections"
    levels["power"] = dict(reversed(list(levels["power"].items())))
    assert assess(levels, [0]) == result


def test_three_services_cannot_share_two_slots_even_if_each_pair_can_choose_distinct_slots():
    levels = dict(air={"A": _grid([0], r=[30, 40])}, water={"W": _grid([5], r=[30, 40])},
                  power={"E": _grid([10], r=[30, 40])})
    record = assess(levels, [0])
    group = record["planes"][0]["groups"][1]
    assert group["tested"] == 8 and group["without_overlap"] == 0
    assert group["upper_m"] is None
    for values in levels.values():
        next(iter(values.values())).outlets["r"].reverse()
    assert assess(levels, [0]) == record


def test_zero_gap_is_distinct_from_material_overlap_and_bound_is_only_necessary():
    levels = _levels()
    levels["air"] = {"A": _grid([33], r1=[20], r2=[30])}
    levels["power"] = {"E": _grid([5], r1=[21], r2=[33])}
    result = assess(levels, [0, 0.001])
    assert result["upper_m"] == 0
    # Air source actually overlaps the power terminal in r2, a different
    # group. A preflight can never return a positive design decision.
    assert result["checks"][0]["status"] == "not_ruled_out"
    assert result["checks"][1]["not_ruled_out"] == []
    assert not result["design_accepted"]


def test_bound_dominates_full_enumeration_and_is_exact_for_independent_groups():
    rng = Random(4105)
    for _ in range(60):
        # Two disjoint bands for source and terminal choices. Each box is
        # one metre wide, so the exact gap is the adjacent x difference - 1.
        def locations():
            return rng.sample(range(7), 2)

        rows = [(locations(), [x + 30 for x in locations()]) for _ in range(3)]
        levels = {s: {s[0]: _grid(a, zone=t)} for s, (a, t) in zip(("air", "water", "power"), rows, strict=True)}
        best = -1
        for variant in product(*(list(product(a, t)) for a, t in rows)):
            xs = sorted(x for pair in variant for x in pair)
            best = max(best, min(b - a - 1 for a, b in zip(xs, xs[1:])))
        assert assess(levels, [1])["upper_m"] == (best if best >= 0 else None)


@pytest.mark.parametrize("gaps", [[], [-1], [float("nan")], [float("inf")], [True]])
def test_bad_clearance_inputs_are_not_downgraded_to_unknown(gaps):
    with pytest.raises(ValueError):
        assess(_levels(), gaps)


def test_missing_inputs_and_reused_layer_ids_are_rejected():
    levels = _levels()
    water = levels["water"].pop("W")
    with pytest.raises(ValueError, match="planes"):
        assess(levels, [0])
    levels["water"]["A"] = water
    with pytest.raises(ValueError, match="distinct"):
        assess(levels, [0])
    levels["water"] = {"W": _grid([], r1=[1])}
    with pytest.raises(ValueError, match="Missing"):
        assess(levels, [0])
    levels["water"] = {"W": _grid([1], r1=[])}
    with pytest.raises(ValueError, match="Missing"):
        assess(levels, [0])
