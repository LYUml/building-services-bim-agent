"""Verify ordered, complete pressure paths against independently recovered endpoints."""

from copy import deepcopy

import pytest

from bsa.plant import bank_revision as revision


@pytest.fixture
def handler():
    from bsa.plant import banks
    from test_shared_annual import model, response, spec

    floor, brief = model(), spec()
    for key, room in floor["ifc_rooms"].items():
        room["guid"] = "Test-" + key
    plan = banks.plan(floor, brief, [1, 2])
    annual = response(plan["banks"])
    annual.update(hvac_peak_hour_kw=2.5, systems={})
    for unit in plan["banks"]:
        annual["systems"]["AH" + unit["tag"]] = {}
        for key, room in unit["rooms"].items():
            policy = room["duty"]["program"]
            annual["zones"][key].update(
                people=policy["people"], outdoor_lps=policy["outdoor_lps"]
            )
    return floor, brief, plan, annual


def test_proposed_and_recovered_geometry_use_the_same_room_identity(handler):
    from bsa.plant import bank_prediction, bank_response, bank_snapshot

    floor, brief, plan, annual = handler
    before = deepcopy(plan)
    state = bank_prediction.services(plan, annual, brief)
    expected = revision.details(floor, state)
    assert len(expected["rooms"]) == 3
    assert expected == bank_response.predicted(floor, plan, annual, brief)
    assert plan == before
    assert revision.details is bank_snapshot.details
    annual["zones"]["Z001"]["supply_lps"] += 0.1
    with pytest.raises(ValueError, match="Annual duties"):
        bank_response.predicted(floor, plan, annual, brief)


@pytest.mark.parametrize("fault", [
    "omit", "permute", "reconnect", "swap_hood", "wrong_service",
    "unknown_node", "extra_run", "wrong_hood_direction", "omit_terminal",
])
def test_interior_connection_must_agree_with_pressure_order(handler, fault):
    from bsa.plant import bank_response

    floor, brief, plan, annual = handler
    bank = plan["banks"][0]
    net = bank["network"]
    ducts = net["ducts"]
    supply = bank["performance"]["sides"]["S"]["paths"]
    runs = max(supply.values(), key=len)
    assert len(runs) >= 4
    if fault == "omit":
        del runs[1]
    elif fault == "permute":
        runs[1], runs[2] = runs[2], runs[1]
    elif fault == "reconnect":
        ducts[runs[2]]["a"] = ducts[runs[1]]["a"]
    elif fault == "swap_hood":
        exhaust = bank["performance"]["sides"]["E"]["paths"]
        runs[0] = next(iter(exhaust.values()))[0]
    elif fault == "wrong_service":
        ducts[runs[2]]["system"] = "E"
    elif fault == "unknown_node":
        ducts[runs[1]]["a"] = "Absent"
    elif fault == "extra_run":
        ducts["unused"] = dict(ducts[runs[1]], system="X")
    elif fault == "wrong_hood_direction":
        hood = ducts[runs[0]]
        hood["a"], hood["b"] = hood["b"], hood["a"]
    else:
        terminal = next(iter(supply))
        del supply[terminal], net["roles"][terminal]
    with pytest.raises(ValueError, match="path|duct|passage|weather|terminal"):
        bank_response.predicted(floor, plan, annual, brief)


@pytest.mark.parametrize("mixed,trim", [(True, False), (False, True), (True, True)])
def test_return_air_and_terminal_heaters_keep_complete_service_paths(mixed, trim):
    from bsa.plant import banks, service_topology
    from test_air_mixing import config
    from test_shared_annual import model, spec

    brief = spec()
    air = brief["shared_air"]
    if mixed:
        air["return_air"] = config()
        for unit in air["units"]:
            unit["mixing_box"] = True
    plan = banks.plan(model(), brief, [1, 2], heaters={"Z001"} if trim else set())
    for bank in plan["banks"]:
        net = bank["network"]
        assert ("air_balance" in net) == mixed
        paths = service_topology.handler_paths(net)
        assert paths.keys() == net["roles"].keys()
        assert any(n["kind"] == "heater" for n in net["nodes"].values()) == trim
        for terminal, (side, runs) in paths.items():
            route = revision.path(bank, terminal, side)
            assert [r["mark"] for r in route["runs"]] == runs
            assert route["runs"][0]["service"] == {"S": "OA", "E": "EA"}[side]
