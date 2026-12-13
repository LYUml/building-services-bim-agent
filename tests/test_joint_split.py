"""Check simultaneous siting by enumeration, independent of the MILP search."""

from itertools import product
import math

import numpy as np
import pytest
import shapely as sh

from bsa.split_system import joint, layout, sound

LIMIT = 55
B = {"split": {"window_dba": LIMIT}}


def test_inter_room_conflicts_match_direct_pairs_with_mixed_heights():
    rng = np.random.default_rng(30402)
    groups = []
    for group, n in enumerate((65, 68, 25, 2)):
        items = []
        for i in range(n):
            x, y = rng.integers(0, 8, 2)
            z = group * 1.5 if group > 1 else int(rng.integers(0, 4))
            row = dict(footprint=sh.box(x, y, x + 1, y + 1), z_band=(z, z + 1))
            if i == 0 and group == 0:
                row.pop("z_band")
            items.append(row)
        groups.append(items)
    rows = [(g, r) for g, items in enumerate(groups) for r in items]
    expected = {
        (i, j)
        for j, (g, r) in enumerate(rows)
        for i, (h, q) in enumerate(rows[:j])
        if h != g and joint.overlap(r, q)
    }
    actual = list(joint.conflicts(groups))
    assert expected == set(actual) and len(actual) == len(expected)


def option(slot, z, score, power, ok=True):
    return dict(
        score=score,
        ok=ok,
        footprint=sh.box(slot, 0, slot + 0.6, 0.6),
        z_band=(z, z + 0.6),
        energy=np.array(power) * 10**3.5,
    )


def solve(groups):
    winners, log = joint.choose(groups, LIMIT)
    result = layout.floor_result(winners, B)
    assert result["failed"] == 0 and log["search_complete"]
    assert log["retained_score_gap_bound"] <= 1e-5
    return winners, result["quality"], log


def test_joint_rack_conflict_uses_elevations():
    base = option(0, 0, 75, [3, 4])
    above = option(0, 3, 74, [4, 2])
    blocked = option(0, 0.4, 79, [1, 1])
    winners, _, log = solve([[base], [above, blocked]])
    assert winners[1] is above and log["conflicts"] == 1
    with pytest.raises(ValueError, match="overlap"):
        layout.floor_result([base, blocked], B)
    with pytest.raises(ValueError):
        solve([[base], [blocked]])


def test_coincident_noise_changes_selection():
    groups = [
        [option(0, 0, 78, [12, 1])],
        [option(0, 3, 78, [12, 1]), option(1, 3, 77, [1, 13])],
    ]
    picks, score, _ = solve(groups)
    assert picks[1] is groups[1][1]
    independent, _ = layout.optimize([groups[1]], B)
    assert independent[0] is groups[1][0]
    assert score > layout.floor_result([groups[0][0], independent[0]], B)["quality"] + 1
    too_loud = option(0, 6, 80, [89, 1])
    with pytest.raises(ValueError):
        solve([groups[0], [too_loud]])


def test_out_of_scope_and_limit():
    quiet = option(1, 0, 75, [0.5, 1])
    assert solve([[quiet]])[1] == pytest.approx(95)
    assert solve([[option(1, 0, 70, [100])]])[1] == pytest.approx(70)
    with pytest.raises(ValueError):
        solve([[option(0, 0, 75, [1], ok=False)]])
    with pytest.raises(ValueError):
        solve([[option(0, 0, 75, [np.nan])]])
    with pytest.raises(ValueError):
        joint.choose([[quiet]], 55, max_calls=0)


def test_objective_matches_exhaustive_choices():
    rng = np.random.default_rng(93270)
    for trial in range(20):
        groups = [
            [
                option(
                    i * 2 + j / 4,
                    3 * (i % 3),
                    rng.uniform(60, 80),
                    rng.uniform(0.025, 25, 7),
                )
                for j in range(4)
            ]
            for i in range(4)
        ]
        _, score, _ = solve(groups)
        independent = max(
            sum(q["score"] for q in items) / len(items)
            + min(20, LIMIT - 10 * math.log10(max(sum(p["energy"] for p in items))))
            for items in product(*groups)
        )
        assert abs(score - independent) < 1e-5, trial


def test_geometry_from_all_storeys():
    cfg = dict(all_storeys=True, directivity=2, window_dba=55, far_field_m=1.0)
    floors = {
        str(i): [
            dict(
                p=sh.box(-0.4, 0, 0.4, 0.2),
                kind="WINDOW",
                id="w" + str(i),
                z=3 * i,
                h=2,
            )
        ]
        for i in range(3)
    }
    windows = sound.survey_windows(floors, "0", cfg)
    units = {
        "O001": dict(xyz=[0, 2, 1], cooling_lwa=58),
        "O002": dict(xyz=[0, 2, 4], cooling_lwa=58),
    }
    res = sound.review(units, windows, cfg)
    assert len(res["receivers"]) == 3
    for w in res["receivers"]:
        assert len(w["sources_dba"]) == 2
        e = sum(
            2 * 10**4.7 / math.dist(u["xyz"], w["xyz"]) ** 2 for u in units.values()
        )
        assert w["sum_dba"] == pytest.approx(10 * math.log10(e))
