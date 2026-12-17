"""Keep the wind and pressure boundaries fixed while moving complete branches."""

from copy import deepcopy
import math
from pathlib import Path

import pytest
import shapely as sh
from shapely.affinity import rotate, translate
from bsa.plant import room_layout, room_trees, routed_issue, routed_exterior as ext
from test_room_layout import PIN, inputs as sample
from test_room_outdoor import inputs
from test_room_plant import case
from test_routed_exterior import criteria, station, scene


@pytest.mark.parametrize("angle", [0, 33, -91])
def test_end_feed_keeps_endpoints_and_rebuilds_branches(angle):
    polygon = rotate(sh.box(0, 0, 7, 4), angle, origin=(0, 0))
    _, spec = sample(polygon)
    unit = spec["units"][0]
    options = list(room_trees.placements(polygon, 3, unit, spec, end_feed=True))
    assert options and len(options) == 3 * len(
        list(room_trees.placements(polygon, 3, unit, spec))
    )

    def outlets(option):
        x, y = option["centre"]
        a = option["angle"]
        return [(x + d * math.cos(a), y + d * math.sin(a)) for d in option["stations"]]

    for i in range(0, len(options), 3):
        reference = options[i]
        for alternative in options[i + 1 : i + 3]:
            assert 0 in alternative["stations"] and alternative["shift_m"] != 0
            assert all(
                math.dist(a, b) < 1e-7
                for a, b in zip(outlets(reference), outlets(alternative), strict=True)
            )
            edges = next(
                room_trees.trees(
                    alternative["stations"],
                    alternative["bands"],
                    alternative["offset"],
                    105,
                )
            )
            assert sum(q for (a, _), q in edges.items() if a == (0, 0)) == 315


@pytest.mark.parametrize("bad", [[], [True], [1, 1], [0], [-1, 2], "both", None])
def test_only_explicit_distinct_access_sides(bad):
    _, spec = inputs()
    spec["units"][0]["access_sides"] = bad
    with pytest.raises(ValueError, match="service sides"):
        room_layout.validate(spec, PIN)


def test_access_restriction_applies_to_selected_end():
    _, spec = inputs()
    unit = dict(spec["units"][0], access_sides=[-1])
    cabinet = dict(xyz=[0, 0, 2], angle=0.5)
    assert (
        room_layout.access(cabinet, unit, sh.box(-5, -5, 5, 5), [], 0.02)["side"] == -1
    )
    with pytest.raises(ValueError, match="panel"):
        room_layout.access(cabinet, unit, sh.box(-5, -5, 5, 5), [], 0.02, side=1)


@pytest.fixture
def outside(monkeypatch):
    data, spec = inputs()
    spec["plant"] = case()[1]["plant"]
    spec["exterior"] = dict(
        criteria(),
        max_aligned_h=1,
        powers_dba={
            "EA": {"Test branch": 40},
            "OA": {"Test branch": 40},
            "outdoor": {"Test external": 60},
        },
    )
    w = scene()[0]
    w["prism"]["wkt"] = translate(sh.from_wkt(w["prism"]["wkt"]), 12, 0).wkt
    w["xyz"][0] += 12
    data["inventory"] = {"WINDOW": 1}
    study = {}
    src = room_layout.develop(data, spec, PIN, study)
    st = station()
    st[0][:3] = 218
    monkeypatch.setattr(ext, "weather", lambda *_: st)
    monkeypatch.setattr(ext, "location", lambda *_: {})
    monkeypatch.setattr(ext.sound, "survey_windows", lambda *_: [w])
    return data, study, src, st, w


def test_peak_pair_survives_facade_reselection(outside):
    from test_routed_annual import config

    data, before, _, _, _ = outside
    spec = deepcopy(before["brief"])
    spec["simulation"] = dict(
        config(), epw_sha256=spec["exterior"]["epw_sha256"], equipment_w_m2=4
    )
    spec["loads"]["101"].update(base_fraction=0, fixed_sensible_w=0)
    group = spec["plant"]["101"]
    spec["exterior"]["powers_dba"]["outdoor"]["Upgrade"] = 60
    group.update(
        cooling_w=1,
        reselection=dict(
            source="Synthetic pair at all approved lengths",
            basis="assumption",
            net_at_runs=True,
            same_installation=True,
            allowance_h=0,
            options=[dict(selection="Upgrade", cooling_w=2900, heating_w=2700)],
        ),
    )
    original = deepcopy(spec)
    study = {}
    source = room_layout.develop(data, spec, PIN, study)
    tag = study["rooms"]["101"]["initial"]["unit"]
    assert source["services"][tag]["dx"]["selection"] == "Upgrade"
    history = {}
    result, issued, plan = routed_issue.fit_layout(
        None, source, PIN, data, study, None, study["rooms"], history
    )
    assert history["trials"][-1]["selected"]
    assert issued["issued"]["101"]["plant"]["ratings"]["cooling_w"] == 2900
    actual = plan["service_design"]["groups"][tag]["dx"]
    assert actual == result["services"][tag]["dx"]
    assert actual["source"] == group["reselection"]["source"]
    assert actual["selection"] == "Upgrade"
    assert spec == original


def test_move_complete_intake_then_check_both_pipe_axes_and_prior_screen(
    outside, monkeypatch
):
    data, study, src, st, w = outside
    before = deepcopy((study, src))
    history = {}
    result, issued, plan = routed_issue.fit_layout(
        None, src, PIN, data, study, None, study["rooms"], history
    )
    assert before == (study, src)
    assert history["before"]["maximum_h"] == 3 and plan["exterior"]["maximum_h"] == 0
    assert history["trials"][-1]["selected"] and plan["facade_recovery"] == history
    zone = issued["issued"]["101"]["ventilation"]
    inlet = zone["intake"]
    for key in ("unit", "hood", "terminal"):
        k = inlet[key]
        assert math.dist(result["nodes"][k]["xyz"], src["nodes"][k]["xyz"]) > 0.1
    out = zone["extract"]["hood"]
    assert (
        result["nodes"][out] == src["nodes"][out]
        and result["exterior"] == src["exterior"]
    )
    monkeypatch.syspath_prepend(
        Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac"
    )
    import check_routed_exterior as audit

    rows = []
    items = {
        k: dict(axis_m=[p["start"], p["end"]])
        for k, p in plan["services"]["pipes"].items()
    }

    def review():
        return audit.relocation(
            result,
            items,
            plan["exterior"]["sources"],
            {"w": (sh.from_wkt(w["prism"]["wkt"]), 0, 3)},
            st[0][st[1] > 0],
            plan,
            rows.append,
        )

    assert review()["rejected_h"] == 3 and len(rows) == 3
    history["before"]["peak_dba"] += 0.01
    with pytest.raises(ValueError, match="alternative"):
        review()


@pytest.mark.parametrize(
    "reason", ["wind", "frozen", "unreleased", "evidence", "retry"]
)
def test_no_fabricated_solution_or_unrequested_move(outside, reason, monkeypatch):
    data, study, src, st, _ = outside
    allowed = study["rooms"]
    exception = ValueError
    match = "one-room search"
    if reason == "wind":
        st[0][:3] = 180
    elif reason == "frozen":
        allowed = ()
        exception = ext.ExposureConflict
        match = "alignment"
    elif reason == "unreleased":
        allowed = {"other"}
    elif reason == "evidence":
        data["pending"].append(dict(kind="IfcWindow"))
        match = "ambiguous window"
    elif reason == "retry":

        def reject(*args):
            raise ValueError("Blocked access")

        monkeypatch.setattr(room_layout, "audit", reject)
    history = {}
    before = deepcopy((study, src))
    with pytest.raises(exception, match=match):
        routed_issue.fit_layout(None, src, PIN, data, study, None, allowed, history)
    assert before == (study, src)
    if reason == "retry":
        # Some pairs fail earlier in full piping, before reaching the audit.
        assert all(not row.get("selected") for row in history["trials"])
        stages = {row["reason"].split(". ")[0] for row in history["trials"]}
        assert stages == {"Blocked access", "No feasible direct pipe layout"}
    if reason in ("frozen", "evidence"):
        assert not history
