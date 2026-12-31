"""Thermostat options never amend authority, equipment or the comfort threshold."""

from copy import deepcopy
from pathlib import Path
import json

import pytest

from bsa.roomair import controls, design, control_report

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def brief():
    b = json.loads((ROOT / "benchmarks/low-speed/brief.json").read_bytes())
    b["control_study"] = dict(
        source="Test allowance", heating_c=[23.1, 23.2], max_extra_kwh=10
    )
    return b


@pytest.mark.parametrize(
    "invalid",
    [
        {"heating_c": [23]},
        {"heating_c": [24]},
        {"heating_c": [23.1, 23.1]},
        {"heating_c": [True]},
        {"heating_c": [float("nan")]},
        {"heating_c": [23.124]},
        {"max_extra_kwh": float("inf")},
        {"max_extra_kwh": -1},
        {"source": " "},
        {"comfort_fraction": 0.5},
    ],
)
def test_control_limits(brief, invalid):
    design.validate(brief)
    brief["control_study"].update(invalid)
    with pytest.raises(ValueError):
        design.validate(brief)


def test_guessed_selection_rejected(brief):
    brief["_room_heat_c"] = {"Z001": 23.1}
    with pytest.raises(ValueError, match="verified plan"):
        design.validate(brief)


def scenario(heating=23, total=100):
    def hours(n):
        return dict(
            status="pass" if n >= 80 else "fail",
            hours=100,
            inside_hours=n,
            unavailable_hours=0,
        )

    def zone(heat):
        return dict(
            comfort=hours(90),
            sensitivity=hours(79 if heat == 23 else 82),
            heat_c=heat,
            unmet_heating_h=0,
            unmet_cooling_h=0,
            unmet_pass=True,
        )

    return {
        mode: dict(
            total_kwh=total,
            peak_hour_kw=10,
            hours=8760,
            shgc=0.35,
            warnings=[],
            zones={
                "Z001": zone(heating),
                "Z002": dict(zone(23), sensitivity=hours(87)),
            },
        )
        for mode in controls.MODES
    }


def test_lowest_passing_and_rollback(brief):
    a = scenario()
    target = controls.target_keys(a)
    assert target == ["Z001"]
    for limit, expected in [(10, 2), (3, 0)]:
        trials = []
        for result in (
            a,
            scenario(23.1, 107),
            scenario(23.2, 106),
            scenario(23.5, 111),
        ):
            reasons = controls.assess(a, result, {"max_extra_kwh": limit})
            trials.append(dict(reasons=reasons, cases=controls.compact(result)))
        i, note = controls.choose(trials, target)
        assert i == expected
        if not expected:
            assert controls.status(
                dict(attempts=trials, selected=i, heat_c={}, reason=note)
            )["hold"]
    assert controls.choose([trials[2]], [])[0] == 0


@pytest.mark.parametrize(
    "fault", ["hours", "comfort", "gap", "unmet", "warning", "electricity"]
)
def test_second_calculation_can_veto_an_apparent_fix(fault):
    a = scenario()
    result = scenario(23.1, 105)
    q = result["near_rating"]
    other = q["zones"]["Z002"]
    if fault == "hours":
        other["sensitivity"]["inside_hours"] -= 1
    if fault == "comfort":
        other["comfort"]["status"] = "fail"
    if fault == "gap":
        other["comfort"]["unavailable_hours"] = 1
    if fault == "unmet":
        other["unmet_heating_h"] = 1
    if fault == "warning":
        q["warnings"] = ["changed applicability"]
    if fault == "electricity":
        q["total_kwh"] = 111
    failures = controls.assess(a, result, {"max_extra_kwh": 10})
    assert len(failures) == 1 and failures[0].startswith("near_rating")


def test_heating_duty_and_paired_unit_gate(brief):
    r = dict(
        key="Z001",
        id="orig",
        net_area_m2=10,
        glass_m2=2,
        base=False,
        roof=False,
        h=3,
        facade_m=4,
    )
    initial = design.duty(r, brief)
    selected = design.choose(initial, brief)
    row = dict(
        key="Z001",
        room="orig",
        indoor=selected[0],
        outdoor=selected[1],
        services={"air": {"fan_pa": 31}},
    )
    b = dict(brief, _room_heat_c={"Z001": 23.1})
    aligned, problem = controls.prediction([r], [row], b)
    assert problem is None and aligned[0]["balanced_pa"] == 31
    assert aligned[0]["cooling_w"] == initial["cooling_w"]
    cold = b["loads"]["cold_c"]
    assert aligned[0]["heating_w"] / initial["heating_w"] == pytest.approx(
        (23.1 - cold) / (23 - cold)
    )
    wrong = dict(row, outdoor="Wrong pair")
    assert "equipment change" in controls.prediction([r], [wrong], b)[1]
    no_capacity = deepcopy(b)
    for pair in no_capacity["devices"]:
        pair[4] = 1
    assert "insufficient capacity" in controls.prediction([r], [row], no_capacity)[1]


def test_independent_readbacks(brief):
    result = scenario(23.1, 105)
    result["reference"] = scenario()["base"]
    for z in result["reference"]["zones"].values():
        z["heat_c"] = brief["simulation"]["reference_heat_c"]
    rows = [dict(key=k) for k in ("Z001", "Z002")]
    b = dict(brief, _room_heat_c={"Z001": 23.1})
    case = dict(cases=controls.compact(result), heating_c=23.1, reasons=[])
    study = dict(attempts=[case], selected=0, reason="Approved test")
    plan = dict(rooms=rows, control_study=study)
    receipt = dict(survey=dict(control={r["key"]: controls.note(r, b) for r in rows}))
    controls.verify_final(plan, receipt, result, b)
    lines = [
        control_report.TITLE,
        study["reason"],
        " ".join(control_report.trial_fields(study, 0)),
    ]
    lines.extend(" ".join(control_report.zone_fields(study, r["key"])) for r in rows)
    control_report.verify_report(" ".join(lines), study)
    with pytest.raises(ValueError, match="change"):
        control_report.verify_report(" ".join(lines[:-1]), study)
    changed = deepcopy(result)
    changed["base"]["total_kwh"] += 0.01
    with pytest.raises(ValueError, match="comparison"):
        controls.verify_final(plan, receipt, changed, b)
    receipt["survey"]["control"]["Z001"] = "Heat 23 C"
    with pytest.raises(ValueError, match="room control"):
        controls.verify_final(plan, receipt, result, b)


@pytest.mark.parametrize(
    "field, bad",
    [("hours", 8759), ("total_kwh", float("nan")), ("total_kwh", -1)],
)
def test_control_comparison_requires_a_valid_annual_reference(field, bad):
    initial = scenario()
    initial["base"][field] = bad
    with pytest.raises(ValueError, match="scope|reference"):
        controls.assess(initial, scenario(23.2), {"max_extra_kwh": 10})


@pytest.mark.parametrize(
    "raw", ['{"total_kwh":1,"total_kwh":0}', '{"total_kwh":1e500}', '{"total_kwh":NaN}']
)
def test_control_receipt_cannot_redefine_a_value_or_hide_a_nonfinite_number(
    tmp_path, monkeypatch, raw
):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    trial = tmp_path / "annual.json"
    trial.write_text(raw, encoding="utf8")
    with pytest.raises(ValueError, match="Duplicate|Nonfinite"):
        controls.load(trial, tmp_path)
    trial.write_text('{"total_kwh":42}', encoding="utf-8-sig")
    assert controls.load(trial, tmp_path) == {"total_kwh": 42}
    with pytest.raises(ValueError, match="Missing control evidence"):
        controls.load(trial, tmp_path / "another-study")
