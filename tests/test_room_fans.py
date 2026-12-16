"""Filter controls on generated local circuits. Synthetic curves only."""

from copy import deepcopy
import pytest
import shapely as sh

from bsa.plant import room_layout, room_reselection, routed_air, routed_response
from test_room_layout import inputs, compile_rooms, PIN
from test_room_reselection import readback, run


def configure(spec, threshold):
    spec["fan_control"] = dict(
        basis="assumption",
        source="Study fan",
        control="variable_speed_constant_volume",
        pressure_basis="path_total_pa",
        rho=1.2,
        added_filter_pa=5,
        minimum_retained_fraction=threshold,
    )
    for i, unit in enumerate(spec["units"]):
        q = unit["max_m3h"] / 3600
        unit["fan_options"] = {
            key + str(i): dict(
                basis="assumption",
                source="Test drive",
                curve=points,
                minimum_speed_ratio=0.18,
                efficiency=efficiency,
                input_limit_w=50,
            )
            for key, points, efficiency in [
                ("A", [[0, 95], [2 * q, 94], [3 * q, 0]], 0.65),
                ("B", [[0, 210], [q, 65], [q * 1.25, 0]], 0.48),
            ]
        }


def small(threshold=0.95):
    data, spec = inputs(sh.box(0, 0, 4, 4))
    spec["units"] = spec["units"][:1]
    spec["units"][0]["max_m3h"] = 160
    configure(spec, threshold)
    return data, spec


@pytest.mark.parametrize("limit,pick", [(0.90, "A0"), (0.95, "B0")])
def test_controlled_speed_is_not_initial_response(limit, pick):
    data, spec = small(limit)
    original = deepcopy(spec)
    source, plan, study = compile_rooms(data, spec)
    assert spec == original
    choice = study["issued"]["T"]["fan"]
    tag = choice["mark"]
    assert source["fans"][tag]["circuits"] == ["R01", "S01"]
    fan = plan["fans"][tag]
    response = plan["filter_response"][tag]
    assert choice["selected"] == fan["selected"] == pick
    assert choice["clean_pa"] == pytest.approx(
        sum(r["final"]["required_pa"] for r in plan["pressure"].values())
    )
    assert choice["loaded_pa"] == pytest.approx(5 + choice["clean_pa"])
    assert (
        limit <= choice["retained_fraction"] == min(response["retained"].values()) < 1
    )
    assert response["reset"]["terminal_m3h"] == response["clean"]["terminal_m3h"]
    assert response["reset"]["speed_ratio"] > response["clean"]["speed_ratio"]
    if pick == "B0":
        assert "Filter retention" in fan["candidates"]["A0"]["rejected"]
    assert not fan["field_verified"]
    source["fans"][tag]["minimum_retained_fraction"] = 1
    with pytest.raises(ValueError, match="Filter retention"):
        routed_response.evaluate(source, plan)


@pytest.mark.parametrize("limit", [0, 1.1, True, None, float("nan")])
def test_control_limit_required(limit):
    _, spec = small(limit)
    with pytest.raises(ValueError):
        room_layout.validate(spec, PIN)


def test_rejected_drive_does_not_change_the_saved_network():
    data, spec = small()
    source, plan, _ = compile_rooms(data, spec)
    baseline = deepcopy(source)
    failed = deepcopy(source)
    failed["fans"]["F01"]["minimum_retained_fraction"] = 1
    with pytest.raises(ValueError, match="filter loading"):
        routed_air.size_network(failed)
    assert source == baseline
    assert routed_air.size_network(source)["fans"] == plan["fans"]


@pytest.mark.parametrize(
    "fault", ["control", "density", "curve", "power", "extra", "absent", "incomplete"]
)
def test_distinct_product_curve_and_common_policy(fault):
    _, spec = small()
    u = spec["units"][0]
    control = spec["fan_control"]
    if fault == "control":
        control["control"] = "constant pressure"
    if fault == "density":
        control["rho"] = 1.1
    if fault == "curve":
        u["fan_options"]["A0"]["curve"] = [[0, 75], [0.1, 95]]
    if fault == "power":
        u["fan_options"]["B0"]["input_limit_w"] = 0
    if fault == "extra":
        control["circuits"] = ["T"]
    if fault == "absent":
        del spec["fan_control"]
    if fault == "incomplete":
        del u["fan_options"]
    with pytest.raises(ValueError):
        room_layout.validate(spec, PIN)


def test_replace_the_released_fan_only():
    data, spec = small(0.90)
    data["elements"].append(
        dict(data["elements"][0], id="y", guid="other", wkt=sh.box(5, 0, 9, 4).wkt)
    )
    data["rooms"]["other"] = {}
    spec["rooms"]["U"] = dict(guid="other", use="Test")
    spec["loads"]["U"] = deepcopy(spec["loads"]["T"])
    spec["units"].append(
        dict(spec["units"][0], selection="Larger", sensible_w=1300, max_m3h=250)
    )
    configure(spec, 0.90)
    source, plan, study = compile_rooms(data, spec)
    study["brief_sha256"] = PIN
    previous = source, plan, readback(plan)
    order = dict(
        schema=room_reselection.CHANGE,
        previous_sha256="f" * 64,
        source="Change T",
        loads={"T": dict(spec["loads"]["T"], fixed_sensible_w=210)},
    )
    issued = run(data, previous, order)
    change = room_reselection.compare(previous, *issued, order)
    assert issued[0]["fans"]["F02"] == source["fans"]["F02"]
    assert issued[0]["fans"]["F01"] != source["fans"]["F01"]
    assert change["room_changes"]["T"]["after"]["fan"]["selected"] == "A1"
    issued[0]["fans"]["F02"]["added_filter_pa"] = 6
    with pytest.raises(ValueError, match="Protected fan"):
        room_reselection.compare(previous, *issued, order)


def test_filter_failure_cannot_be_hidden_by_an_unrelated_layout_hold():
    data, spec = small(1)
    report = {}
    with pytest.raises(
        ValueError, match="layouts under filter loading.*Filter retention"
    ):
        room_layout.develop(data, spec, PIN, report)
    item = report["rooms"]["T"]
    assert item["fan_holds"]["under filter loading"]["count"] > 0
    assert "issued" not in report and not item["options"]


def test_no_increment_allows_a_unit_fraction():
    data, spec = small(1)
    spec["fan_control"]["added_filter_pa"] = 0
    _, plan, _ = compile_rooms(data, spec)
    assert plan["filter_response"]["F01"]["status"] == "no_increment"
