"""Named room load changes on a hypothetical two-room assembly."""

from copy import deepcopy
from math import tau

import pytest
import shapely as sh

from test_room_layout import inputs, PIN, compile_rooms
from bsa.plant import room_reselection as revise, room_layout, routed_issue


def readback(plan):
    items = {}
    for tag, row in plan["nodes"].items():
        items[tag] = dict(
            selection=row["selection"],
            xyz=row["xyz"],
            rotation=row["angle"],
            airflow=row.get("duty_m3h"),
            pinned=False,
            ports=[],
            mark=tag,
        )
        if row["kind"] != "terminal":
            items[tag].pop("airflow")
    for tag, row in plan["ducts"].items():
        items[tag] = dict(
            mm=row["mm"], m=row["m"], q=row["q"], pinned=False, ports=[], mark=tag
        )
        for key, side in [("a", "start"), ("b", "end")]:
            for owner, other in [(tag, row[key]), (row[key], tag)]:
                items[owner]["ports"].append(
                    dict(
                        connected=True,
                        owners=[other],
                        direction=key,
                        flow=row["q"],
                        mm=row["mm"],
                        xyz=row[side],
                    )
                )
    return {"items": items}


@pytest.fixture
def job():
    data, spec = inputs(sh.box(0, 0, 4, 4))
    data["elements"].append(
        dict(data["elements"][0], id="y", guid="other", wkt=sh.box(5, 0, 9, 4).wkt)
    )
    data["rooms"]["other"] = {}
    spec["rooms"]["U"] = dict(guid="other", use="Test")
    spec["loads"]["U"] = deepcopy(spec["loads"]["T"])
    spec["units"][0]["max_m3h"] = 160
    source, plan, study = compile_rooms(data, spec)
    study["brief_sha256"] = PIN
    order = dict(
        schema=revise.CHANGE,
        previous_sha256="f" * 64,
        source="Test added heat gain",
        loads={"T": dict(spec["loads"]["T"], fixed_sensible_w=210)},
    )
    return data, (source, plan, readback(plan)), order


def run(data, prev, order):
    study = {}
    src = revise.reselect(data, prev, order, study)
    study["brief_sha256"] = PIN
    plan = routed_issue.build(None, src, PIN, survey=data)
    room_layout.audit(data, study, plan)
    return src, plan, readback(plan)


def test_load_reselects_and_release_can_be_reversed(job):
    data, prev, order = job
    snapshot = deepcopy(job)
    actual = run(data, prev, order)
    change = revise.compare(prev, *actual, order)
    assert change["affected_circuits"] == ["R01", "S01"]
    assert change["unchanged_terminals"] == 2
    room = change["room_changes"]["T"]
    a, b = room["before"], room["after"]
    assert (a["selection"], a["pairs"], len(a["ducts"])) == ("Test 650", 1, 2)
    assert (b["selection"], b["pairs"], len(b["ducts"])) == ("Test 1300", 2, 10)
    assert b["scheduled_m3h"] == pytest.approx(216.6)
    assert room["previous_shortfall"] == pytest.approx(
        dict(sensible_w=144.2, unit_m3h=56.6, ends_m3h=46.6)
    )
    reverse = dict(order, loads={"T": prev[1]["room_layout"]["brief"]["loads"]["T"]})
    final = run(data, actual, reverse)
    undo = revise.compare(actual, *final, reverse)
    assert undo["room_changes"]["T"]["after"] == a
    assert final[0]["nodes"] == prev[0]["nodes"]
    assert final[0]["circuits"] == prev[0]["circuits"]
    assert snapshot == job


@pytest.mark.parametrize(
    "fault",
    [
        "capacity",
        "missing",
        "unchanged",
        "unknown",
        "empty",
        "negative",
        "scope",
        "pinned",
        "height",
        "terminal",
    ],
)
def test_invalid_or_infeasible_load_order_keeps_source(job, fault):
    data, prev, order = job
    v = order["loads"]["T"]
    if fault == "capacity":
        v["fixed_sensible_w"] = 2300
    if fault == "missing":
        del v["min_m3h"]
    if fault == "unchanged":
        v["fixed_sensible_w"] = 0
    if fault == "unknown":
        order["loads"]["X"] = v
    if fault == "empty":
        order["loads"] = {}
    if fault == "negative":
        v["min_m3h"] = -5
    if fault == "scope":
        order["terminals"] = {}
    if fault == "pinned":
        prev[2]["items"]["U01"]["pinned"] = True
    if fault == "height":
        prev[1]["ceiling_reserves"] = {"T": {"underside_m": 2.21}}
    if fault == "terminal":
        v["min_m3h"] = 1200
    saved = deepcopy(prev)
    with pytest.raises(ValueError):
        run(data, prev, order)
    assert prev == saved


@pytest.mark.parametrize(
    "fault",
    [
        "move",
        "pressure",
        "diameter",
        "flow",
        "neighbor",
        "display",
        "orientation",
        "source",
    ],
)
def test_unchanged_unit_and_duct_protection(job, fault):
    data, prev, order = job
    actual = run(data, prev, order)
    src, plan, obs = actual
    obs = deepcopy(obs)
    parts = obs["items"]
    parts["U02"]["ports"].reverse()
    parts["U02"]["rotation"] += tau
    revise.compare(prev, src, plan, obs, order)
    if fault == "move":
        parts["U02"]["xyz"][1] += 0.04
    if fault == "pressure":
        plan["pressure"]["R02"]["reserve_pa"] += 1
    if fault == "diameter":
        parts["DS02A"]["mm"] += 1
    if fault == "flow":
        parts["U02"]["ports"][0]["flow"] = 0
    if fault == "neighbor":
        parts["U02"]["ports"][0]["owners"] = ["X"]
    if fault == "display":
        parts["DS02A"]["displayed_flow"] = {"text": "0"}
    if fault == "orientation":
        parts["U02"]["rotation"] += 0.01
    if fault == "source":
        src["nodes"]["S02A"]["label"][0] += 0.25
    with pytest.raises(ValueError, match="Protected"):
        revise.compare(prev, src, plan, obs, order)
