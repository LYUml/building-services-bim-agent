"""Synthetic ventilation profiles without project-specific marks or positions."""

from copy import deepcopy
import math
import pytest
import shapely as sh
from shapely.affinity import rotate

from bsa.plant import room_layout, room_outdoor, room_reselection
from test_room_layout import compile_rooms, PIN
from test_room_thermal import exercise
from test_room_fans import configure
from test_room_reselection import readback, run


def inputs(angle=0):
    data, spec = exercise()
    section = data["enclosure_review"]["Floor"]
    cell = section["cells"][0]
    for obj in [cell, *data["elements"]]:
        obj["wkt"] = rotate(sh.from_wkt(obj["wkt"]), angle, origin=(0, 0)).wkt
    for item in cell["exposure"]["faces"]:
        item.update(
            mark="w1" if item["wall"] == "b" else item["wall"],
            opposite="EXTERNAL" if item["wall"] == "b" else "INTERNAL",
        )
    data["elements"][0]["guid"] = "b"
    cell["walls"] = ["b"]
    configure(spec, 0.88)
    spec["service"] = room_outdoor.SERVICE
    eq = dict(
        selection="Test unit",
        size=[0.35, 0.34, 0.24],
        min_m3h=20,
        max_m3h=180,
        available_pa=55,
        reserve_pa=6,
        fixed_pa=4,
        access_m=0.24,
        fan_options=spec["units"][0]["fan_options"],
    )
    outlet = dict(
        selection="Test branch",
        size=[0.28, 0.28, 0.21],
        loss_pa=8,
        min_m3h=20,
        max_m3h=180,
    )
    spec["ventilation"] = dict(
        rooms=["101"],
        source="Test assumed constants",
        hood=outlet,
        terminal=deepcopy(outlet),
        hood_clear_m=1.6,
        opening_clear_m=0.2,
        step_m=0.25,
        intake=dict(eq, sensible_w=600, latent_w=600, cooling_w=1100, heating_w=1250),
        extract=deepcopy(eq),
    )
    return data, spec


@pytest.mark.parametrize("angle", [0, 29.4, 110, 262])
def test_facade_from_cell(angle):
    data, spec = inputs(angle)
    original = deepcopy(spec)
    src, plan, study = compile_rooms(data, spec)
    assert spec == original
    assert len(src["circuits"]) == 6 and len(plan["fans"]) == 3
    vents = study["issued"]["101"]["ventilation"]
    assert vents["required_lps"] == pytest.approx(18)
    assert vents["scheduled_m3h"] == pytest.approx(64.8)
    assert not vents["field_verified"] and vents["hood_clear_m"] >= 1.6
    assert vents["terminal_separation_m"] >= 1.2
    assert vents["required"]["cooling_w"] == pytest.approx(
        (0.018 * 1.2 * (1000 * 10 + 0.004 * 2500000) + vents["supply_fan_w"]) * 1.1
    )
    assert vents["required"]["heating_w"] == pytest.approx(
        0.018 * 1.2 * 20 * 1000 * 1.1
    )
    assert sum(k.startswith("MA-") for k in plan["levels"][0]["objects"]) == 3
    assert {row["probe"] for row in plan["levels"][0]["air_openings"]} == {
        vents[k]["probe"] for k in ("intake", "extract")
    }


def test_joint_reselection_and_pinned_access():
    data, spec = inputs()
    src, plan, study = compile_rooms(data, spec)
    study["brief_sha256"] = PIN
    prev = (src, plan, readback(plan))
    order = dict(
        schema=room_reselection.CHANGE,
        source="Three people",
        previous_sha256="f" * 64,
        loads={"101": dict(spec["loads"]["101"], people=3)},
    )
    fresh = run(data, prev, order)
    delta = room_reselection.compare(prev, *fresh, order)
    assert sorted(src["circuits"]) == delta["affected_circuits"]
    change = delta["room_changes"]["101"]
    assert change["before"]["ventilation"]["scheduled_m3h"] == 64.8
    assert change["after"]["ventilation"]["scheduled_m3h"] == 86.4
    prev[2]["items"][change["before"]["ventilation"]["extract"]["hood"]]["pinned"] = (
        True
    )
    with pytest.raises(ValueError, match="Pinned"):
        run(data, prev, order)


@pytest.mark.parametrize(
    "field,value",
    [
        ("step_m", 0),
        ("rooms", ["BAD"]),
        ("rooms", ["101", "101"]),
        ("hood_clear_m", float("nan")),
        ("opening_clear_m", False),
        ("source", ""),
    ],
)
def test_evidence_required(field, value):
    _, spec = inputs()
    spec["ventilation"][field] = value
    with pytest.raises(ValueError):
        room_layout.validate(spec, PIN)


@pytest.mark.parametrize("part", ["latent_w", "sensible_w", "cooling_w", "heating_w"])
def test_check_all_treatment_limits(part):
    _, spec = inputs()
    spec["ventilation"]["intake"][part] = 10
    with pytest.raises(ValueError, match=part):
        room_outdoor.treatment(
            spec, dict(lps=10.01, sensible_w=123, latent_w=190, heating_w=235), 1.234
        )


def test_round_up_at_design_flow_and_allow_for_loaded_input():
    _, spec = inputs()
    case = dict(lps=10.01, sensible_w=123, latent_w=190, heating_w=235)
    result = room_outdoor.treatment(spec, case, 1.234)
    assert result["scheduled_m3h"] == 36.1
    assert math.isclose(
        result["required"]["cooling_w"], 1.1 * (313 * 36.1 / (3.6 * 10.01) + 1.234)
    )


def test_peak_with_fan_heat_requires_one_complete_approved_coil():
    _, spec = inputs()
    case = dict(lps=10, sensible_w=540, latent_w=300, heating_w=1200)
    cold = dict(
        code="Cold", sensible_w=700, latent_w=600, cooling_w=1100, heating_w=1250
    )
    hot = dict(cold, code="Hot", sensible_w=600, heating_w=1400)
    options = [cold, hot]
    spec["simulation"] = dict(intake_coils=dict(options=options))
    assert room_outdoor.treatment(spec, case, 0)["required"]["heating_w"] == 1320
    with pytest.raises(ValueError, match="Cold.*heating_w.*Hot.*sensible_w"):
        room_outdoor.treatment(spec, case, 10)
    options.append(dict(hot, code="Both", sensible_w=700))
    result = room_outdoor.treatment(spec, case, 10)
    assert result["required"]["sensible_w"] == pytest.approx(605)
    assert spec["ventilation"]["intake"]["sensible_w"] == 600


@pytest.mark.parametrize(
    "cause", ["disputed", "internal", "door", "pressure", "damaged"]
)
def test_no_arbitrary_exterior(cause):
    data, spec = inputs()
    face = data["enclosure_review"]["Floor"]["cells"][0]["exposure"]["faces"][1]
    if cause == "disputed":
        face.update(role="unresolved", declared_external=True)
    if cause == "internal":
        face["opposite"] = "INTERNAL"
    if cause == "door":
        data["elements"].append(
            dict(
                data["elements"][0],
                kind="DOOR",
                category="opening",
                id="o9",
                guid="y",
                h=2,
            )
        )
    if cause == "pressure":
        spec["fan_control"]["minimum_retained_fraction"] = 1
    if cause == "damaged":
        face["mark"] = "missing"
    with pytest.raises(ValueError, match="No paired facade"):
        compile_rooms(data, spec)
