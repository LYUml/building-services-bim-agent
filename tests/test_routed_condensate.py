"""Synthetic intake, rotated wall, registered outlet options and coil water faults."""

import math
from pathlib import Path

import numpy as np
import pytest
from bsa.plant import room_layout, room_reselection, routed_condensate
from test_room_layout import compile_rooms, PIN
from test_room_outdoor import inputs
from test_room_plant import case
from test_room_reselection import run, readback


def sample(angle=0):
    data, spec = inputs(angle)
    vent = spec["ventilation"]
    vent["intake"]["size"][0] = 0.72
    drain = vent["intake_drain"] = case()[1]["plant"]["101"]["drain"]
    drain["C"].pop("offset_m")
    drain["C"]["offsets_m"] = [0.14, 0.29, -0.29]
    drain["runs_m"] = [0.65, 1.52, 1.8]
    return data, spec


@pytest.mark.parametrize("angle", [0, 37])
def test_pick_a_clear_tap_and_protect_the_receptor(angle):
    data, spec = sample(angle)
    source, plan, study = compile_rooms(data, spec)
    study["brief_sha256"] = PIN
    previous = readback(plan)
    record = study["rooms"]["101"]["intake_tap"]
    assert abs(record["offset_m"]) == 0.29 and record["rejected"][0]["offset_m"] == 0.14
    tag = study["issued"]["101"]["ventilation"]["intake"]["unit"]
    assert set(source["services"]) == {tag}
    d = source["services"][tag]["drain"]
    assert d["cooling_kw_th"] == 1.1
    model = dict(tag=tag)
    routed_condensate.bind(model, plan)
    assert model["drain"]["mark"] == d["C"]["mark"]
    order = dict(
        schema=room_reselection.CHANGE,
        source="test",
        previous_sha256="f" * 64,
        loads={"101": dict(spec["loads"]["101"], people=3)},
    )
    previous["services"] = dict(
        items={d["target"]: dict(pinned=False), d["C"]["mark"]: dict(pinned=False)}
    )
    pre = source, plan, previous
    fresh = run(data, pre, order)
    assert tag in fresh[0]["services"]
    previous["services"]["items"][d["target"]]["pinned"] = True
    with pytest.raises(ValueError, match="Pinned"):
        run(data, pre, order)
    plan["services"]["pipes"][d["C"]["mark"]]["a"] = "other"
    with pytest.raises(ValueError, match="branch"):
        routed_condensate.bind(model, plan)


def test_only_clashing_position_cannot_be_issued():
    data, spec = sample()
    spec["ventilation"]["intake_drain"]["C"]["offsets_m"] = [0.14]
    with pytest.raises(ValueError):
        compile_rooms(data, spec)


@pytest.mark.parametrize("offsets", [[], [False], [0, 0], [0.15, float("nan")]])
def test_permitted_taps(offsets):
    _, spec = sample()
    spec["ventilation"]["intake_drain"]["C"]["offsets_m"] = offsets
    with pytest.raises(ValueError, match="offsets"):
        room_layout.validate(spec, PIN)


def test_water_balance_uses_a_short_step_maximum():
    unit = dict(tag="O", latent_w=900)
    rate = np.array([0.0, 0.0001])
    signal = np.array([False, True])
    change = rate * 1860 * 14
    load = 2501000 * rate + change

    def check():
        return routed_condensate.summary(unit, rate, signal, 0.0002, load, change, 10)

    row = check()
    assert row["kg"] == pytest.approx(0.36)
    assert row["peak_kg_h"] == pytest.approx(0.72) and not row["connected"]
    unit["drain"] = dict(density_kg_m3=990, duty_lph=0.7, half_full_lph=30)
    with pytest.raises(ValueError, match="capacity"):
        check()
    unit["drain"]["duty_lph"] = 1
    assert check()["peak_lph"] == pytest.approx(0.72 / 0.99)
    load[1] += 0.01
    with pytest.raises(ValueError, match="latent"):
        check()


def test_reopen_retains_full_split_failure_and_rejects_any_other_fault(monkeypatch):
    monkeypatch.syspath_prepend(
        Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac"
    )
    from check_routed_condensate import service_scope

    spec = {"ventilation": {"intake_drain": {"grade": 0.0125}, "rooms": ["zone"]}}
    source = dict(
        circuits={s: dict(system=s, unit="inlet") for s in ("OA", "S")},
        services={"inlet": {"drain": {"C": {"mark": "outlet"}, "target": "break"}}},
    )
    line = dict(unit="inlet", service="SS Condensate 1", mark="outlet", end="break")
    error = dict(mark="inlet", reason="incomplete split services")
    raw = dict(status="fail", pending=[], errors=[error], lines=[line])
    assert service_scope(spec, source, raw)["full_split_review"] == dict(
        status="fail", errors=[error]
    )
    with pytest.raises(ValueError):
        service_scope({}, source, raw)
    for bad in (
        dict(status="pass", errors=[]),
        dict(pending=[{}]),
        dict(lines=[]),
        dict(lines=[line, line]),
        dict(lines=[dict(line, end="other")]),
        dict(errors=[dict(error, mark="other")]),
        dict(errors=[error, dict(error, reason="air continuity")]),
    ):
        with pytest.raises(ValueError):
            service_scope(spec, source, {**raw, **bad})


def test_inspect_both_corners_of_inclined_outlet(monkeypatch):
    monkeypatch.syspath_prepend(
        Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac"
    )
    from check_room_outdoor import check_outlet

    g = 0.0125
    h = math.hypot(1, g)
    port = dict(origin_m=[3, 2, 1], normal=[1 / h, 0, -g / h])
    pts = [(3 + 0.024 * g / h, 2 + t, 1 + 0.024 / h) for t in (-0.024, 0.024)]
    check_outlet(pts, port, math.pi / 2, g)
    with pytest.raises(ValueError, match="direction"):
        check_outlet(pts, port, math.pi / 2, 0)
    with pytest.raises(ValueError, match="collar"):
        check_outlet([pts[0], (3, 2.024, pts[1][2])], port, math.pi / 2, g)
