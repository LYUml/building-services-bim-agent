"""Revisions must reconcile retained work with placement, acoustic and length limits."""

from copy import deepcopy
from itertools import combinations, product

import numpy as np
import pytest
import shapely as sh

from bsa.split_system import outdoor_air as air
from bsa.split_system import outdoor_retention as rt


LIMITS = dict(minimum_weather_spacing_m=3.14, terminal_spacing_m=1.5, clearance_m=0.02)
CFG = dict(
    balanced_ventilation=dict(hood_tolerance_m=0.02),
    far_field_m=0.5,
    directivity=2,
    window_dba=55,
)


def option(mark, x, *, length=2, flow=20, bore=160, box=None, band=(1, 2), power=40):
    hood = ("OA" if mark[1] == "S" else "EA") + mark
    key = mark[2:]
    e = dict(
        terminal=mark,
        zone="Z" + key,
        code=mark[1],
        guid="room" + key,
        fan="F" + mark,
        hood=hood,
        lps=flow,
    )
    nodes = {
        k: dict(xyz=[x, y, 2], size=[0.3] * 3, selection=k)
        for k, y in [(mark, 0), ("F" + mark, 1), (hood, 2)]
    }
    run = dict(m=length / 2, mm=bore)
    net = dict(nodes=nodes, ducts={"B" + mark: run, "D" + hood: run})
    cut = dict(
        guid="wall",
        axis=1,
        centre_m=[x, 0.4, 2],
        depth_m=0.2,
        opening_m=bore / 1000 + 0.07,
        duct="B" + mark,
    )
    shape = box if box is not None else sh.box(x - 0.1, -0.2, x + 0.1, 2.2)
    return dict(
        entry=e, network=net, cut=cut, duty=dict(fan_lwa=power, hood_lwa=power)
    ), [(mark, shape, *band)]


def previous(*options):
    return {
        e["terminal"]: dict(
            zone=e["zone"], guid=e["guid"], lps=e["lps"], layout=rt.plan_layout(c)
        )
        for c, _ in options
        for e in [c["entry"]]
    }


def review(circuits):
    return dict(circuits=circuits, noise=dict(worst_dba=55))


def trial(groups, prior, first):
    original = deepcopy((groups, prior))
    selected = rt.solve(
        groups,
        prior,
        review({k: groups[k][i][0] for k, i in first.items()}),
        LIMITS,
        {},
        lambda point: np.array([[0, 6, 2], [0, 7, 2]]),
        CFG,
        review,
    )
    assert (groups, prior) == original
    return selected


def test_keep_previous_diameter_at_lower_duty_when_pressure_allows():
    orig = option("VX101", 4)
    changes = [option("VX101", 4, flow=10, bore=125), option("VX101", 4, flow=10)]
    sol = trial({"VX101": changes}, previous(orig), dict(VX101=0))
    r = sol["retention"]
    assert r["selected"]["changed"] == []
    assert r["initial"]["changed"] == ["VX101"] and not r["initial"]["same_lps"]
    assert sol["circuits"]["VX101"]["entry"]["lps"] == 10


def test_equal_duty_change_cannot_displace_unchanged_branch():
    old = option("VS100", 0)
    groups = dict(
        VS100=[option("VS100", 8), old],
        VX100=[option("VX100", 1, flow=10), option("VX100", 6, flow=10)],
    )
    prior = previous(old, option("VX100", 1))
    r = trial(groups, prior, dict(VS100=0, VX100=0))["retention"]
    assert r["minimum_same_flow_changes"] == 0 and r["selected"]["changed"] == ["VX100"]
    assert "longer_alternative" not in r


def test_different_air_direction_needs_an_edit_even_with_the_same_cut():
    prior = previous(option("VS107", 0), option("VX107", 7))
    groups = dict(
        VS107=[option("VS107", 7)],
        VX107=[option("VX107", 0, bore=125), option("VX107", 0)],
    )
    r = trial(groups, prior, dict(VS107=0, VX107=0))["retention"]
    assert r["selected"]["matching_cuts"] == dict(VS107="VX107", VX107="VS107")
    assert r["selected"]["same_lps"] == ["VS107", "VX107"]


def test_more_duct_retains_an_extra_mark_but_loses_on_length_limit():
    original = option("VS101", 5, length=3)
    r = trial(
        dict(VS101=[option("VS101", 9), original]), previous(original), dict(VS101=0)
    )["retention"]
    assert (
        r["longer_alternative"]["changed"] == []
        and r["longer_alternative"]["duct_m"] == 3
    )
    assert r["selected"]["duct_m"] == 2 and r["minimum_same_flow_changes"] == 1
    assert "longer option" in next(rt.reasons(r))[2]


def test_separate_exhaust_forces_reconsideration_of_both_main_branches():
    s, x = option("VS102", 0), option("VX102", 6)
    groups = dict(
        VS102=[s, option("VS102", 6)],
        VX102=[x, option("VX102", 0)],
        WX001=[option("WX001", 2)],
    )
    proof = trial(groups, previous(s, x), dict(VS102=1, VX102=1, WX001=0))["retention"]
    assert proof["reasons"]["VS102"] == dict(
        reason="hood", peer="WX001", maximum_m=2.0, required_m=3.14, examined=1
    )
    assert proof["reasons"]["VX102"]["reason"] == "shared"


@pytest.mark.parametrize("height,edits", [(1.99, 1), (2.01, 1), (2.04, 0)])
def test_overlapping_access_boxes_trigger_an_exact_exclusion(height, edits):
    first = option("VS111", 0)
    second = option("VS110", 9, box=sh.box(0.04, 0, 7, 0.5), band=(height, height + 1))
    result = trial(
        dict(VS111=[first], VS110=[second, option("VS110", 16)]),
        previous(first, second),
        dict(VS111=0, VS110=1),
    )
    assert (
        result["retention"]["solid_conflicts"] == edits
        and result["retention"]["solves"] == 1 + edits
    )


def test_combined_noise_prevents_reusing_the_old_branch():
    bad = option("VS101", 0, power=80)
    proof = trial(dict(VS101=[bad, option("VS101", 8)]), previous(bad), dict(VS101=1))[
        "retention"
    ]
    assert proof["selected"]["changed"] == ["VS101"]
    with pytest.raises(ValueError, match="minimum"):
        trial(dict(VS101=[bad]), previous(bad), dict(VS101=0))


def test_compressed_cross_constraints_equal_enumeration_for_mixed_groups():
    groups = {
        k: [option(k, s) for s in coords]
        for k, coords in (
            ("VS111", [0, 1, 3, 4, 6] * 53),
            ("VX111", [2, 4, 6, 7]),
            ("WX222", [0, 1, 4, 8]),
        )
    }
    found = {
        (a, i, b, j)
        for a, left, b, right in rt.conflicts(groups, LIMITS)
        for i, j in product(left, right)
    }
    expected = {
        (a, i, b, j)
        for a, b in combinations(groups, 2)
        for (i, (c, _)), (j, (other, _)) in product(
            enumerate(groups[a]), enumerate(groups[b])
        )
        if not air.separate(c, other, LIMITS)
    }
    assert found == expected


def test_bind_prior_and_current_native_geometry_and_report():
    kept = option("VS101", 0)
    group = dict(VS101=[option("VS101", 9), kept])
    proposal = dict(
        revision=dict(previous_issue_sha256="1" * 64),
        balanced_ventilation=trial(group, previous(kept), dict(VS101=0)),
    )
    c, _ = kept
    record = dict(
        circuits=dict(
            VS101=dict(
                operating=dict(lps=20),
                guid="room101",
                zone="Z101",
                layout=rt.plan_layout(c),
            )
        )
    )
    data = dict(
        previous=record, current=deepcopy(record), changed=dict(layout=[], flow=[])
    )
    proof = rt.verify(data, proposal, bind=True)
    data["retention"] = proof
    rt.verify(data, proposal)
    body = " ".join(
        " ".join(v.split())
        for v in [
            rt.TITLE,
            rt.NOTE,
            rt.headline(proof),
            proof["scope"],
            *[" ".join(r) for r in rt.comparisons(proof)],
        ]
    )
    rt.verify_report(body, proof)
    with pytest.raises(ValueError, match="evidence"):
        rt.verify_report(body.replace("Issued", "Unverified"), proof)
    for side in ("previous", "current"):
        broken = deepcopy(data)
        broken[side]["circuits"]["VS101"]["layout"]["nodes"]["VS101"]["xyz"][0] = 1
        with pytest.raises(ValueError, match="comparison"):
            rt.verify(broken, proposal)
    with pytest.raises(ValueError, match="verified revision"):
        rt.history(dict(balanced_ventilation=proposal["balanced_ventilation"]))
    data["retention"]["alternatives"] = 0
    with pytest.raises(ValueError, match="retention evidence"):
        rt.verify(data, proposal)


def test_no_reassignment_to_a_different_physical_room():
    p = previous(option("VS101", 0))
    p["VS101"]["guid"] = "annex"
    with pytest.raises(ValueError, match="identity"):
        trial(dict(VS101=[option("VS101", 0)]), p, dict(VS101=0))
