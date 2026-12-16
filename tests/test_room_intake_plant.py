"""Exercise the dedicated neutral air plant independently of the room units."""

from pathlib import Path
from copy import deepcopy

import pytest
from bsa.plant import room_intake_drain, room_layout, room_siting
from test_room_layout import compile_rooms, PIN
from test_room_plant import case
from test_routed_condensate import sample


def test_protected_room_includes_all_nested_service_records(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    from check_room_reselection import same_room

    before = dict(
        unit="U", pairs=1, worst_pa=51.5, intake_dx={"ratings": {"heating_w": 1000}}
    )
    after = deepcopy(before)
    after["worst_pa"] += 1e-6
    assert same_room(before, after)
    assert not same_room(before, dict(after, pairs=True))
    assert not same_room(before, dict(after, extra=1))
    assert not same_room(before, dict(after, worst_pa=51.6))
    after["intake_dx"]["ratings"]["heating_w"] += 1e-6
    assert not same_room(before, after)
    del after["intake_dx"]
    assert not same_room(before, after)


def assembly(angle=0):
    data, spec = sample(angle)
    vent = spec["ventilation"]
    pair = case()[1]["plant"]["101"]
    pair.pop("drain")
    pair.update(
        service_side=-1, net_at_runs=True, compatible=vent["intake"]["selection"]
    )
    pair["dx"]["L"]["offset_m"] = 0.19
    pair["dx"]["G"]["offset_m"] = 0.335
    vent["intake_dx"] = {"101": pair}
    return data, spec


@pytest.mark.parametrize("angle", [0, 31, -47])
def test_separate_pair_at_rotated_intake(angle):
    data, spec = assembly(angle)
    before = deepcopy(spec)
    source, plan, study = compile_rooms(data, spec)
    assert before == spec
    intake = study["issued"]["101"]["ventilation"]["intake"]
    assert intake["access"]["side"] == -1
    tag = intake["unit"]
    groups = source["services"][tag]
    assert groups.keys() == {"drain", "dx"}
    targets = intake["plant"]["targets"]
    assert targets["drain"] != targets["dx"]
    pipes = plan["services"]["pipes"]
    assert len(pipes) == 3
    for code in ("L", "G", "C"):
        route = "drain" if code == "C" else "dx"
        line = pipes[groups[route][code]["mark"]]
        assert (line["a"], line["b"]) == (tag, targets[route])
        assert (line["start"][2] > line["end"][2]) == (code == "C")
    assert len(plan["levels"][0]["air_openings"]) == 5


@pytest.mark.parametrize(
    "field,value",
    [
        ("compatible", "other"),
        ("net_at_runs", False),
        ("service_side", False),
        ("service_side", 0),
        ("cooling_w", 1000),
        ("heating_w", 1200),
        ("heating_w", float("inf")),
    ],
)
def test_reject_unmatched_or_undersized_plant(field, value):
    _, spec = assembly()
    spec["ventilation"]["intake_dx"]["101"][field] = value
    with pytest.raises(ValueError):
        room_layout.validate(spec, PIN)


def test_reserve_for_every_permitted_coil_not_just_the_initial_one():
    _, spec = assembly()
    opt = {"cooling_w": 2900, "heating_w": 2700}
    spec["simulation"] = dict(intake_coils=dict(options=[opt]))
    room_intake_drain.validate_dx(spec)
    opt["heating_w"] += 1
    with pytest.raises(ValueError, match="heating_w"):
        room_intake_drain.validate_dx(spec)


@pytest.mark.parametrize("case", ["drain", "room", "origin", "mark"])
def test_derive_taps_only_for_an_authorised_wet_machine(case):
    _, spec = assembly()
    v = spec["ventilation"]
    group = v["intake_dx"]["101"]
    if case == "drain":
        v.pop("intake_drain")
    elif case == "room":
        v["intake_dx"] = {"other": group}
    elif case == "origin":
        group["dx"]["G"]["offset_m"] = float("nan")
    else:
        group["dx"]["L"]["mark"] = "borrowed"
    with pytest.raises(ValueError):
        room_layout.validate(spec, PIN)


def test_attached_coil_moves_in_the_exposure_search_only_with_its_intake():
    side = dict(
        result=dict(hood="H", unit="U"),
        network=dict(
            nodes={"H": dict(xyz=[1, 2, 3]), "U": dict(xyz=[1, 3, 3], angle=0)},
            services={"U": dict(dx=dict(target="X"))},
        ),
    )
    source = deepcopy(side["network"])
    source["nodes"]["H"]["xyz"][0] += 3
    source["nodes"]["U"]["xyz"][0] += 3
    assert room_siting.movable_pair(side, source)
    start = {"H": dict(xyz=[4, 2, 3]), "X": dict(xyz=[4, -2, 3])}
    result = room_siting.translated(dict(sources=start), side, {"H": [1, 2, 3]})
    assert result == {"H": [1, 2, 3], "X": [1, -2, 3]}
    assert start["X"]["xyz"] == [4, -2, 3]
    source["nodes"]["U"]["angle"] = 0.5
    assert not room_siting.movable_pair(side, source)
    source["nodes"]["U"].update(angle=0, xyz=[4, 3.02, 3])
    assert not room_siting.movable_pair(side, source)


def test_reopened_services_must_bind_the_correct_indoor_and_outdoor_units(monkeypatch):
    monkeypatch.syspath_prepend(
        Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac"
    )
    from check_routed_condensate import service_scope

    data, spec = assembly()
    source, _, study = compile_rooms(data, spec)
    unit = study["issued"]["101"]["ventilation"]["intake"]["unit"]
    pair = source["services"][unit]
    lines = []
    for kind, key, label in [
        ("dx", "L", "Liquid"),
        ("dx", "G", "Gas"),
        ("drain", "C", "Condensate"),
    ]:
        lines.append(
            dict(
                unit=unit,
                mark=pair[kind][key]["mark"],
                service="SS " + label + " 1",
                end=pair[kind]["target"],
            )
        )

    def check(**delta):
        raw = dict(lines=lines, errors=[], pending=[], status="pass")
        return service_scope(spec, source, {**raw, **delta})

    assert check()["full_split_review"] == dict(status="pass", errors=[])
    for bad in (
        dict(lines=lines[1:]),
        dict(lines=[lines[0], dict(lines[1], end="other"), lines[2]]),
        dict(lines=[lines[0], dict(lines[1], service="SS Liquid 2"), lines[2]]),
        dict(lines=[dict(lines[0], unit="other"), *lines[1:]]),
        dict(
            errors=[dict(mark=unit, reason="incomplete split services")], status="fail"
        ),
        dict(pending=[{"reason": "untraced piping port"}]),
    ):
        with pytest.raises(ValueError):
            check(**bad)


def test_wrong_access_side_in_reopened_selection_is_rejected(monkeypatch):
    monkeypatch.syspath_prepend(
        Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac"
    )
    from check_room_plant import verify_intake

    data, spec = assembly()
    source, plan, study = compile_rooms(data, spec)
    duty = study["issued"]["101"]["ventilation"]
    duty["intake"]["access"]["side"] = 1
    with pytest.raises(ValueError, match="operating range or access"):
        verify_intake(spec, "101", {}, None, [], duty, source, plan, {}, None)
