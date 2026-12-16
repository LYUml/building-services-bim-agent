"""Constrained re-selection when cooling equipment blocks the outdoor paths."""

import numpy as np
import pytest
import shapely as sh

from bsa.plant import bank_exhaust_route as branches
from bsa.split_system import outdoor_air as vent, outdoor_fit as fit


def candidate(key="Z011", station=1, offset=0, retained=False):
    return dict(
        choice=dict(key=key, mount=station),
        ok=True,
        retained=retained,
        score=10 - station,
        footprint=sh.box(offset - 0.25, -0.5, offset + 0.25, 0.5),
        row=dict(
            coords=[offset, -0.5, offset, 0.5],
            services=dict(outdoor_xyz=[offset, 4, 2]),
        ),
        energy=np.array([1e4, 2e4]),
    )


def pair(width=6):
    def branch(code, x):
        position = dict(t=dict(xyz=[x, 0, 2]), h=dict(xyz=[x, 4, 2]))
        return dict(
            entry=dict(terminal="t", hood="h", code=code),
            network=dict(nodes=position),
        ), sh.box(x - 0.2, -0.2, x + 0.2, 4.2)

    return (
        dict(
            terminal_spacing_m=1.5,
            minimum_discharge_spacing_m=2,
            minimum_weather_spacing_m=3.1,
            clearance_m=0.02,
        ),
        dict(S=[branch("S", 0)], X=[branch("X", width)]),
    )


@pytest.mark.parametrize(
    "reason", ["supply", "exhaust", "hood", "condenser", "reservation"]
)
def test_each_local_constraint_protects_the_pair(reason):
    air, paths = pair()
    option = candidate(offset=3)
    assert fit.compatible(option, paths, air)
    if reason == "supply":
        option["row"]["coords"][:2] = [1.1, 0.1]
    elif reason == "exhaust":
        option["row"]["coords"][2:] = [5.0, 0.1]
    elif reason == "hood":
        air["minimum_weather_spacing_m"] = 6.01
    elif reason == "condenser":
        option["row"]["services"]["outdoor_xyz"] = [1.0, 4.0, 2.0]
    else:
        option["footprint"] = sh.box(-1, 2, 1, 3)
    assert not fit.compatible(option, paths, air)


def test_floor_reselect_keeps_adjacent_work_and_rechecks_selected_routes(monkeypatch):
    blocked = candidate(retained=True)
    adjacent = candidate("Z007", offset=3, retained=True)
    clash = candidate(station=2, offset=3)
    clear = candidate(station=3, offset=-3)
    checked = []

    def observe(m, b, chosen):
        checked.append([r["choice"]["mount"] for r in chosen])
        if chosen[0] is blocked:
            raise vent.NoPair("Z011", "Supply conflicts with return")

    monkeypatch.setattr(fit, "check", observe)
    monkeypatch.setattr(fit, "pool", lambda m, b, z: pair())
    original = [[blocked, clash, clear], [adjacent]]
    selected, proof = fit.choose(
        {}, dict(split=dict(window_dba=55)), original, preserve=True
    )
    assert selected[0] is clear and selected[1] is adjacent
    assert len(original[0]) == 3 and checked == [[1, 1], [3, 1]]
    assert proof["minimum_replacements"] == 1
    evidence = proof["ventilation_reselection"]["Z011"]["installations"]["Z011"]
    assert evidence == dict(original=blocked["choice"], candidates=3, compatible=2)


def test_one_failed_room_cannot_restart_the_search_forever(monkeypatch):
    def conflict(*args):
        raise vent.NoPair("Z023", "Insufficient spacing")

    monkeypatch.setattr(fit, "check", conflict)
    monkeypatch.setattr(fit, "pool", lambda *a: pair())
    options = [candidate("Z042", offset=3)]
    options[0]["choice"]["zone_key"] = "Z023"
    with pytest.raises(ValueError, match="after re-selection"):
        fit.choose({}, dict(split=dict(window_dba=55)), [options], preserve=False)
    with pytest.raises(ValueError, match="No coordinated"):
        fit.choose(
            {}, dict(split=dict(window_dba=55)), [[candidate("Z023")]], preserve=False
        )


def test_nearer_jamb_cut_stays_in_the_original_clear_band():
    room = dict(p=sh.box(0, 0, 4, 4), z=0)
    wall = dict(p=sh.box(0, 4, 4, 4.3), guid="a", id="W", z=0, h=3)
    opening = dict(category="opening", guid="Door", p=sh.box(2, 4, 4, 4.3), z=0, h=3)
    args = (
        room,
        wall,
        [opening],
        dict(centre_m=2.4),
        dict(opening_margin_m=0.04, clearance_m=0.02, opening_head_m=0.05),
        160,
    )
    old = list(branches.candidates(*args))
    more = list(branches.candidates(*args, refine=True))
    assert len(old) == 3 and more[:3] == old and len(more) == 9
    for cut, _, _ in more:
        x, y, z = cut["centre_m"]
        assert 0.14 <= x <= 1.86
        assert (y, z) == (4.15, 2.4)
        assert cut["opening_m"] == pytest.approx(0.24)


def test_spatial_index_preserves_vertical_separation_and_first_conflict():
    region = sh.box(0, 0, 1, 1)
    index = vent.ReservedSpace(
        [("high", region, 3, 4), ("first", region, 1, 2), ("second", region, 1, 2)]
    )
    assert index.conflict([("a", region, 2.04, 2.9)], 0.02) is None
    assert index.conflict([("a", region, 2.01, 2.9)], 0.02) == "first"
    assert index.conflict([("a", sh.box(5, 5, 6, 6), 1, 2)], 0.02) is None


def test_refine_only_the_blocked_room_and_keep_failures_visible(monkeypatch):
    seen = []

    def trial(m, b, a, refined):
        seen.append(set(refined))
        if "Z099" not in refined or b.get("impossible"):
            raise vent.NoPair("Z099", "grille")
        return dict(accepted=True)

    monkeypatch.setattr(vent, "place", trial)
    assert vent.design({}, {}, {})["refined_wall_bands"] == ["Z099"]
    assert seen == [set(), {"Z099"}]
    with pytest.raises(vent.NoPair, match="grille"):
        vent.design({}, dict(impossible=True), {})
    assert len(seen) == 4


def test_reflow_preserves_tags_and_dimensions_or_restores_sheet():
    from bsa.plant import bank_annotation as notes, bank_sheet

    page = bank_sheet.Page(
        dict(source="Geometry fixture", credit="Test", label="HVAC"),
        "M-330",
        "Test",
        60,
        (0, 0),
        register=True,
    )
    page.line(50, 221, 50, 299)
    page.line(62, 221, 62, 299)
    anchors = {"FVS071": (50, 260)}
    paths = [((50, 235), (50, 285))]
    frame = (8, 220, 90, 300)
    original = page.doc["entities"].copy()
    ink = notes.dimensions(page, paths, frame)
    with pytest.raises(ValueError, match="No clear label"):
        notes.tags(page, anchors, frame, ink)
    page.doc["entities"][:] = original
    with pytest.raises(ValueError):
        notes.branch_annotations(page, anchors, paths, (48, 225, 62, 290))
    assert page.doc["entities"] == original
    notes.branch_annotations(page, anchors, paths, frame)
    label, dim = page.doc["entities"][len(original) :]
    assert label["text"] == "FVS071"
    assert dim["kind"] == "dimension"
    # The dimension may move to the other side of the duct or farther out.
    assert dim["distance"] < 0 or dim["distance"] >= 26 * page.scale
    assert dim["p1"] == page.pt(50, 235) and dim["p2"] == page.pt(50, 285)
    assert len({q["id"] for q in page.doc["entities"]}) == len(original) + 2


@pytest.mark.parametrize("bound", [None, 51, 49])
@pytest.mark.parametrize("revised", [False, True])
def test_lower_wind_exposure_still_needs_a_feasible_and_quiet_air_route(
    monkeypatch, bound, revised
):
    from bsa.split_system import wind_design as wind

    a, b = candidate(), candidate(station=2, offset=3)
    for i, opt in enumerate((a, b)):
        opt.update(
            component_hours=8 - i, route=dict(slot=dict(along=[i, 1 - i])), wind={}
        )
        opt["row"]["key"] = "Z011"
    model = dict(
        zones=[dict(key="Z011", floor="ground")],
        mounts=dict(Z011=[]),
        receivers=dict(level=[]),
    )
    plan = dict(
        choices=[a["choice"]], balanced_ventilation=dict(noise=dict(worst_dba=50))
    )
    expected = {"VS011": {"guid": "office"}} if revised else None
    if revised:
        plan["revision"] = dict(previous_issue_sha256="a" * 64)
        plan["balanced_ventilation"]["retention"] = dict(prior=expected)
    monkeypatch.setattr(wind.spaces, "parse", lambda m: {"ground": []})
    monkeypatch.setattr(wind.facade, "Survey", lambda *a: None)
    monkeypatch.setattr(wind, "option_group", lambda *args: ([a, b], {}))

    def verify(m, settings, chosen, *, prior):
        assert prior == expected
        assert chosen[0] is b
        if bound is None:
            raise vent.NoPair("Z011", "Conflicts with exhaust")
        return dict(noise=dict(worst_dba=bound))

    monkeypatch.setattr(fit, "check", verify)
    chosen, evidence = wind.search(model, dict(split=dict(window_dba=55)), plan, {})
    assert chosen == [(b if bound == 49 else a)["choice"]]
    assert evidence["status"] == ("moved" if bound == 49 else "ventilation")
    assert evidence["rooms"]["Z011"]["moved"] == (bound == 49)
    assert ("rejected_layout" in evidence) == (bound != 49)
