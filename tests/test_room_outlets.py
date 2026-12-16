"""Project-selected radial assemblies. All curves and limits are synthetic."""

from copy import deepcopy
from pathlib import Path

import pytest
import shapely as sh

from bsa.plant import outlet_schedule, room_outlets as outlets, room_layout, room_trees
from test_room_fans import small
from test_room_layout import PIN, compile_rooms


def option(rows):
    return dict(
        basis="assumption", source="Test plenum", size=[0.4, 0.4, 0.3], points=rows
    )


def brief():
    data, spec = small(0.90)
    spec["supply_outlets"] = dict(
        source="Study only",
        min_reach_fraction=0.62,
        max_overrun_m=3,
        max_nc=27,
        options={
            "Short": option([[80, 4, 1, 15], [170, 9, 1.4, 17]]),
            "Loud": option([[80, 4, 1, 15], [170, 12, 3.5, 28]]),
            "Proposed": option([[80, 5, 2.3, 12], [170, 14, 3.2, 25]]),
        },
    )
    return data, spec


def test_curve_and_nc_bound():
    a = option([[45, 4, 1.7, 10], [95, 9, 2.7, 21], [200, 16, 3.9, 25]])
    for q in (44.9, 201):
        with pytest.raises(ValueError, match="outside"):
            outlets.duty(a, q)
    assert outlets.duty(a, 70) == dict(m3h=70, pa=6.5, t50_m=2.2, nc_bound=21)
    assert outlets.duty(a, 95)["nc_bound"] == 21
    assert outlets.duty(a, 95.1)["nc_bound"] == 25


@pytest.mark.parametrize(
    "fault",
    [
        "fan",
        "basis",
        "blank",
        "name",
        "duplicate",
        "short",
        "pressure",
        "decrease",
        "size",
        "nc",
        "missing",
        "flow",
        "steps",
        "fraction",
        "source",
    ],
)
def test_invalid_table(fault):
    _, spec = brief()
    rule = spec["supply_outlets"]
    options = rule["options"]
    p = options["Short"]
    if fault == "fan":
        del spec["fan_control"]
    if fault == "basis":
        p["basis"] = "actual"
    if fault == "blank":
        p["source"] = " "
    if fault == "name":
        options["a b"] = p
    if fault == "duplicate":
        options["short"] = p
    if fault == "short":
        p["points"].pop()
    if fault == "pressure":
        p["points"][0][1] = 12
    if fault == "decrease":
        p["points"][0][2] = 10
    if fault == "size":
        p["size"][1] = 0.28
    if fault == "nc":
        p["points"][0][3] = None
    if fault == "missing":
        p["points"][0].pop()
    if fault == "flow":
        p["points"][1][0] = 80
    if fault == "steps":
        rule["extra_m3h_per_outlet"] = [8, 4]
    if fault == "fraction":
        rule["min_reach_fraction"] = 0
    if fault == "source":
        rule["source"] = ""
    with pytest.raises(ValueError):
        room_layout.validate(spec, PIN)


def test_reject_shadow_or_repeated_centre():
    shape = sh.box(0, 0, 6, 6).difference(sh.box(2, 2, 7, 7))
    with pytest.raises(ValueError, match="crosses"):
        outlets.sector((5, 1), shape)
    with pytest.raises(ValueError, match="obstructed"):
        outlets.sector((0.5, 0.5), sh.box(0, 0, 4, 4).difference(sh.box(1, 1, 2, 2)))
    with pytest.raises(ValueError, match="Repeated"):
        room_trees.cells(shape, [(1, 1), (1, 1)])
    assert outlets.sector((1, 1), sh.reverse(shape))["near_m"] == 1


def test_automatic_rejection_and_full_replay():
    data, spec = brief()
    snapshot = deepcopy(spec)
    source, plan, study = compile_rooms(data, spec)
    assert spec == snapshot
    holds = study["rooms"]["T"]["holds"]
    assert any("NC bound" in k for k in holds)
    assert any("Short throw" in k for k in holds)
    row = study["issued"]["T"]["outlets"]["S01A"]
    assert row["selection"] == "Proposed"
    assert not row["field_verified"]
    phases = row["states"]
    assert (
        phases["clean"] == phases["reset"]
        and phases["clean"]["m3h"] > phases["unchanged_speed"]["m3h"]
    )
    assert source["nodes"]["S01A"]["loss_pa"] == pytest.approx(12.36)
    assert "loss_curve" not in source["nodes"]["R01A"]
    assert plan["nodes"]["R01A"]["selection"] == spec["terminal"]["selection"]
    plan["nodes"]["S01A"]["selection"] = "Short"
    with pytest.raises(ValueError, match="Unmatched"):
        room_layout.audit(data, study, plan)


@pytest.mark.parametrize(
    "fault",
    ["sheet", "missing", "field", "wrong", "moved", "fake", "state", "flow", None],
)
def test_independent_screen(monkeypatch, fault):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    import check_room_outlets as review
    import check_room_layout

    data, spec = brief()
    source, plan, study = compile_rooms(data, spec)
    marks = ["S01A"]
    tag = marks[0]
    n = source["nodes"][tag]
    positions = [n["xyz"][:2]]
    elements = {
        tag: dict(comment=n["selection"], connectors=[dict(flow_m3h=n["duty_m3h"])])
    }
    receipt = dict(items=plan["nodes"])
    displayed = list(outlet_schedule.rows(study, receipt))
    rows = {(x[0], x[3]): x.copy() for x in displayed}
    issued = study["issued"]["T"]
    first = issued["outlets"][tag]
    if fault == "sheet":
        rows[tag, "Loaded"][-1] = "0.000"
    if fault == "missing":
        del rows[tag, "Controlled"]
    if fault == "wrong":
        elements[tag]["comment"] = "Short"
    if fault == "moved":
        positions[0] = [0.3, 2.0]
    if fault == "field":
        first["field_verified"] = True
    if fault == "fake":
        n["loss_curve"]["source"] = "fake"
    if fault == "state":
        first["states"]["reset"]["t50_m"] += 1
    if fault == "flow":
        elements[tag]["connectors"][0]["flow_m3h"] -= 3

    def run():
        regions = check_room_layout.regions(sh.box(0, 0, 4, 4), positions)
        return review.verify(
            spec,
            issued,
            marks,
            regions,
            elements,
            source["nodes"],
            plan,
            rows,
            displayed.remove,
        )

    if fault:
        with pytest.raises(ValueError):
            run()
    else:
        assert run()[tag]["selection"] == n["selection"] and not rows and not displayed


def test_loaded_throw_triggers_bounded_extra_air_and_full_resizing():
    data, spec = brief()
    rule = spec["supply_outlets"]
    _, _, study = compile_rooms(data, spec)
    before = study["issued"]["T"]["outlets"]["S01A"]["states"]
    rule["min_reach_fraction"] = before["unchanged_speed"]["reach_fraction"] + 1e-5
    assert before["clean"]["reach_fraction"] > rule["min_reach_fraction"]
    rule["extra_m3h_per_outlet"] = [6]
    source, plan, result = compile_rooms(data, spec)
    choice = result["issued"]["T"]
    assert choice["pairs"] == 1
    assert choice["scheduled_m3h"] == pytest.approx(159.6)
    assert plan["unit_m3h"]["U01"] == pytest.approx(dict(S=159.6, E=159.6))
    assert source["nodes"]["S01A"]["loss_pa"] == pytest.approx(12.96)
    assert choice["fan"]["loaded_w"] > study["issued"]["T"]["fan"]["loaded_w"]
    assert (
        choice["outlets"]["S01A"]["states"]["unchanged_speed"]["reach_fraction"]
        >= rule["min_reach_fraction"]
    )
    assert any(
        "Short throw / S01A / Proposed / unchanged_speed" in k
        for k in result["rooms"]["T"]["holds"]
    )


def test_hold_when_no_assembly_supported():
    data, spec = brief()
    spec["supply_outlets"]["max_nc"] = 9
    record = {}
    with pytest.raises(ValueError, match="No feasible"):
        room_layout.develop(data, spec, PIN, record)
    assert any("NC bound" in k for k in record["rooms"]["T"]["holds"])


def test_reject_clean_overshoot_and_outside_curve():
    data, spec = brief()
    _, plan, study = compile_rooms(data, spec)
    rooms, _ = room_layout.profiles(data, spec)
    spec["supply_outlets"]["max_overrun_m"] = 0.05
    with pytest.raises(ValueError, match="Excess throw"):
        outlets.assess(spec, rooms["T"], plan, "F01", ["S01A"])
    spec["supply_outlets"]["max_overrun_m"] = 4
    plan["filter_response"]["F01"]["unchanged_speed"]["terminal_m3h"]["S01A"] = 60
    with pytest.raises(ValueError, match="outside"):
        outlets.assess(spec, rooms["T"], plan, "F01", ["S01A"])


def test_evidence_rollup_keeps_field_review_open():
    data, spec = brief()
    current = compile_rooms(data, spec)[-1]
    stat = outlets.summary(current)
    assert (
        not stat["field_verified"]
        and stat["assumed"] == ["S01A"]
        and stat["devices"] == 1
    )
    assert (
        stat["minimum_reach_fraction"]
        == current["issued"]["T"]["outlets"]["S01A"]["states"]["unchanged_speed"][
            "reach_fraction"
        ]
    )
    del spec["supply_outlets"]
    stat = outlets.summary(compile_rooms(data, spec)[-1])
    assert stat == dict(status="no_ratings", scope="local_supply", field_verified=False)
