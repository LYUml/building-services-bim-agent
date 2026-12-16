"""Rebuild recirculation around unrelated through services, using hypothetical inputs."""

import math
from copy import deepcopy

import pytest
import shapely as sh
from shapely.affinity import rotate

from bsa.plant import (
    bank_annotation,
    room_trees,
    routed_air,
    routed_context,
    routed_piping,
    routed_sheets,
    service_passage,
)
from test_room_layout import inputs
import test_routed_piping

project = test_routed_piping.project


@pytest.mark.parametrize("angle", [0, 90, 148.4, -17, 284.9])
@pytest.mark.parametrize("n", [1, 2])
def test_retained_branches_are_real_spools_in_rotated_rooms(angle, n):
    _, spec = inputs()
    unit = spec["units"][1]
    shape = rotate(sh.box(1, 2, 6, 6), angle, origin=(3.5, 4))
    anchor = dict(xyz=[3.5, 4, 2.6], angle=math.radians(angle))
    choices = list(room_trees.retained_pairs(shape, n, unit, spec, anchor))
    assert {v["angle"] for v in choices} == {
        anchor["angle"] % math.tau,
        (anchor["angle"] + math.pi) % math.tau,
    }
    for pos in [choices[0], choices[-1]]:
        assert pos["cross_feed"] == (n == 2)
        (tree,) = room_trees.trees(pos["stations"], pos["bands"], pos["offset"], 93)
        assert len(tree) == 2 * n - 1 and all(a != b for a, b in tree)
        assert sum(q for (a, b), q in tree.items() if a == (0, 0)) == 93 * n
        src, rates = room_trees.make(
            dict(key="X", floor=0), 27, spec, unit, pos, tree, 2.6
        )
        plan = routed_air.size_network(dict(src, limits=spec["limits"]))
        assert plan["nodes"]["U27"]["xyz"] == anchor["xyz"]
        assert len(plan["ducts"]) == 2 * len(tree)
        assert sum(a["kind"] == "joint" for a in plan["nodes"].values()) == 2 * (n - 1)
        ends = [a for a in plan["nodes"].values() if a["kind"] == "terminal"]
        assert len(ends) == 2 * n and all(
            shape.contains(sh.Point(a["xyz"][:2])) for a in ends
        )
        for k, d in plan["ducts"].items():
            assert math.dist(d["start"], d["end"]) >= spec["min_run_m"] - 1e-6
            assert d["q"] == pytest.approx(rates[k])


@pytest.mark.parametrize("fault", ["large", "zero", "remote", "throw"])
def test_unavailable_anchor_does_not_remove_terminals_or_relax_reach(fault):
    _, spec = inputs()
    spec["max_plan_distance_m"] = 0.03 if fault == "throw" else 6
    anchor = dict(xyz=[49 if fault == "remote" else 2, 2, 2.6], angle=1.75)
    n = {"large": 3, "zero": 0}.get(fault, 2)
    assert not list(
        service_passage.displaced(
            sh.box(0, 0, 4, 4), n, spec["units"][0], spec, True, anchor, False
        )
    )


def test_only_the_transit_room_reserves_foreign_plant(project):
    plan, groups = project
    assert not service_passage.retained(plan, ["corridor"])
    locks = dict(HeatPump=3.0, Gap=1.25)
    ordinary = deepcopy(plan)

    def check(ends, runs):
        routed_context.pipe_space(
            plan, ends, runs, [], dict(clearance_m=0.02, opening_margin_m=0.035)
        )

    assert routed_piping.route(ordinary, groups, check)["HeatPump"]["total_m"] == 4.8
    actual = routed_piping.route(plan, groups, check, retained=locks)
    assert actual["HeatPump"]["total_m"] == 6
    assert not service_passage.retained(plan, ["corridor"])
    for group in groups["Unit"].values():
        group["passage"] = dict(room="office", via=[dict(room="corridor")])
    assert service_passage.retained(plan, ["corridor"]) == locks
    assert not service_passage.retained(plan, ["office", "corridor"])
    assert not service_passage.crossings(plan, "office", locks)
    assert not service_passage.crossings(plan, "unknown", locks)
    blocked = service_passage.crossings(plan, "corridor", locks)
    assert {r["id"] for r in blocked} == {
        "Held-" + m for m in ["HeatPump", "Gap", "Copper", "Vapor", "Waste"]
    }
    assert all(r["kind"] == "RETAINED_SERVICE" for r in blocked)
    drain = next(b for b in blocked if b["id"] == "Held-Waste")
    assert drain["h"] >= 0.025 + 0.052 - 1e-6
    assert drain["p"].contains(sh.Point(-1.5, 1.4))
    pump = next(b for b in blocked if b["id"] == "Held-HeatPump")
    assert pump["p"].area == pytest.approx(1.4)


@pytest.mark.parametrize(
    "protected,why",
    [
        ({"Removed": 1.25}, "target removed"),
        ({"HeatPump": 2.75}, "permitted runs"),
        ({"HeatPump": 0.6}, "No feasible"),
        ({"HeatPump": 3.0}, "new obstacle"),
    ],
)
def test_infeasible_locks_cannot_silently_reroute(project, protected, why):
    plan, groups = project
    before = deepcopy(plan)

    def check(ends, lines):
        if "HeatPump" in ends:
            raise ValueError("new obstacle")

    with pytest.raises(ValueError, match=why):
        routed_piping.route(plan, groups, check, retained=protected)
    assert plan == before


@pytest.mark.parametrize("vertical", [True, False])
@pytest.mark.parametrize("gap,ok", [(0.019, False), (0.02, True), (0.028, True)])
def test_service_envelope_preserves_gap_in_both_projections(gap, ok, vertical):
    scene = [
        dict(
            id="Held-P",
            kind="RETAINED_SERVICE",
            p=sh.box(0, 0, 1, 1),
            category="reserved",
            z=2,
            h=0.1,
        )
    ]
    x, z = (0, 2.1 + gap) if vertical else (1 + gap, 2)

    def review():
        return routed_context.obstacles(
            {"ducts": {}},
            scene,
            [("Bay", sh.box(x, 0, x + 0.3, 0.2), z, z + 0.1)],
            dict(clearance_m=0.02, opening_margin_m=0.035),
        )

    if ok:
        assert not review()
    else:
        with pytest.raises(ValueError, match="Obstruction Bay / Held-P"):
            review()
    scene[0]["kind"] = "COLUMN"
    with pytest.raises(ValueError, match="Obstruction"):
        review()


def test_leader_has_a_clear_bend_two_wings_and_space_for_full_text():
    frame = sh.box(-50, -50, 50, 50)
    symbol = sh.box(-2, -2, 2, 2)
    wall = sh.box(11, -1, 19, 1)
    borders = sh.STRtree([wall])
    opts = bank_annotation.bent_leaders(
        (0, 0), symbol, borders, sh.STRtree([wall, symbol]), frame, 19, 4
    )
    cost, ((x, y, lines), area) = next(opts)
    leader, leg, left, right = lines
    assert leader[1] == leg[0] and leg[1] == left[0] == right[0]
    assert math.dist(*left) == pytest.approx(math.dist(*right))
    assert symbol.boundary.distance(sh.Point(leg[1])) < 1e-6
    assert cost == pytest.approx(14 + math.dist(*leader) + math.dist(*leg))
    assert sh.MultiLineString(lines).distance(wall) > 0.65
    assert area.covers(sh.box(x, y - 2, x + 19, y + 4.8))
    assert frame.covers(area) and not area.intersects(wall)
    with pytest.raises(StopIteration):
        next(
            bank_annotation.bent_leaders(
                (0, 0), symbol, sh.STRtree([frame]), borders, frame, 19, 4
            )
        )
    with pytest.raises(ValueError, match="side schedule"):
        routed_sheets.floor({}, {}, 0, "M", fill=True)
