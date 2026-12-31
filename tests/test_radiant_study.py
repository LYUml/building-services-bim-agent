"""Water supply accounting, rejected numerical runs and source-bound replay."""

import copy

import numpy as np
import pytest

from bsa.roomair import (
    annual,
    electricity,
    operation,
    radiant_meter,
    radiant_model as model,
    radiant_report,
    radiant_study,
)


def policy():
    return dict(
        source="Study assumptions. Check installation.",
        basis="assumption",
        supply_c=55,
        drop_k=5,
        source_w=1800,
        loop_l=8,
        pump_pa=15000,
        pump_efficiency=0.25,
        motor_efficiency=0.45,
        floor_share=0.6,
        options=[dict(rated_w=1000, radiant_fraction=0.7)],
    )


def brief(cfg):
    return dict(
        simulation=dict(operating_hours=[8], electricity_basis={}),
        loads=dict(heat_c=23),
        control_study=dict(radiant=cfg),
    )


def room():
    shape = [(0, 0), (3, 0), (3, 4), (2, 4), (2, 1), (0, 1), (0, 0)]
    return dict(
        key="Z008",
        h=3,
        edges=[
            dict(a=a, b=b, glass=3 if i == 0 else 0)
            for i, (a, b) in enumerate(zip(shape[:-1], shape[1:], strict=True))
        ],
    )


@pytest.mark.parametrize(
    "key,value",
    [
        ("source", ""),
        ("basis", "measured"),
        ("pump_pa", True),
        ("pump_efficiency", 0.6),
        ("loop_l", np.nan),
        ("drop_k", 33),
        ("floor_share", 1),
        ("source_w", 999),
        ("supply_c", 90),
        ("options", []),
        ("unknown", 12),
    ],
)
def test_require_project_bounds(key, value):
    cfg = policy()
    model.validate(brief(cfg))
    cfg[key] = value
    with pytest.raises(ValueError):
        model.validate(brief(cfg))


def test_separate_heat_priority_with_net_receivers():
    cfg = policy()
    prop = model.proposal(room(), cfg, cfg["options"][0])
    shares = prop["receivers"]
    assert sum(shares.values()) == pytest.approx(1)
    assert len(shares) == 7 and shares["Z008W1"] == pytest.approx(2 * shares["Z008W0"])
    assert prop["design_kg_s"] == pytest.approx(1000 / (5 * 4180))
    assert prop["pump_w"] == pytest.approx(prop["design_m3_s"] * 15000 / 0.25)
    src = "ZoneHVAC:EquipmentList, Z008 Equipment, SequentialLoad, ZoneHVAC:PackagedTerminalHeatPump, Z008 PTHP,1,1,,;"
    text = model.model(src, prop)
    assert "Emitter,2,1" in text and "PTHP,1,2" in text
    assert "Pump:VariableSpeed" in text and "PlantLoop," in text
    for other in (
        src + src,
        text,
        src.replace("1,1", "2,1"),
        src.replace("Z008", "Z012"),
    ):
        with pytest.raises(ValueError):
            model.model(other, prop)


def test_receiver_error_never_cancels_across_space_or_time():
    p = {"receivers": {"F": 0.6, "W": 0.4}}
    rad = np.array([100.0, 100.0, 0.0])
    flows = {"F": np.array([80.0, 40.0, 0.0]), "W": np.array([20.0, 60.0, 0.0])}
    actual = radiant_meter.distribution(lambda k, n: flows[k], p, rad)
    assert actual["surface_kwh"] == pytest.approx(actual["radiation_kwh"])
    assert actual["failed_h"] == 2 and actual["first_failed_hour"] == 1
    assert actual["error_kwh"] == pytest.approx(80 / 3.6e6)
    ok = radiant_meter.distribution(lambda k, n: p["receivers"][k] * rad, p, rad)
    assert ok["failed_h"] == 0 and ok["first_failed_hour"] is None


def test_cop_and_pump_once_in_coincident_totals():
    s = dict(
        electricity_basis=dict(
            method="constant_effective_cop",
            heating_cop=2.75,
            cooling_cop=3,
            source="Trial",
        ),
        operating_hours=list(range(1, 25)),
        awake_hours=[10],
    )
    z = np.zeros(8760)
    heat = z.copy()
    heat[9] = 2.75
    pump = z.copy()
    pump[10] = 0.3
    power = z.copy()
    power[9] = 0.4
    enduses = [power + pump, z, z, power, z, z, pump]
    names = annual.METERS + [model.PUMP]
    meters, sums, checks = electricity.estimate(
        s, np.ones(8760, dtype=int), heat, z, {}, enduses, names=names
    )
    assert checks["peak_hour_ending"] == 10 and checks[
        "hvac_peak_hour_kw"
    ] == pytest.approx(1.4)
    assert sums["Electricity:Facility"]["kwh"] == pytest.approx(1.7)
    assert checks["engine_electricity"]["hvac_kwh"] == pytest.approx(0.7)
    assert sums[model.PUMP]["kwh"] == pytest.approx(0.3)
    record = operation.record(s, heat > 0, np.ones_like(heat, dtype=bool), meters)
    assert record["occupied_kwh"] == pytest.approx(1.4)
    assert record["unoccupied_on_kwh"] == pytest.approx(0.3)


def test_trial_cannot_be_selected_or_leak_into_original_equipment():
    first = dict(heating_c=23)
    trial = dict(radiant={}, cases={})
    study = dict(
        attempts=[first, trial],
        selected=0,
        radiant=dict(baseline=0, installed=False, trials=[]),
    )
    assert radiant_report.air_trials(study)["attempts"] == [first]
    study["selected"] = 1
    with pytest.raises(ValueError, match="cannot replace"):
        radiant_report.air_trials(study)
    study.update(selected=0, attempts=[first, trial, first])
    with pytest.raises(ValueError):
        radiant_report.verify("", study)


def test_trial_reasons_and_report_hold(monkeypatch):
    from bsa.roomair import control_result

    cfg = policy()
    p = model.proposal(room(), cfg, cfg["options"][0])
    zone = dict(
        comfort={"inside_hours": 2800},
        sensitivity={"inside_hours": 2000},
        unmet_heating_h=20,
        unmet_cooling_h=0,
    )
    before = {
        m: dict(zones={"Z008": zone}, hvac_kwh=1200, hvac_peak_hour_kw=3.2)
        for m in radiant_study.MODES
    }
    after = copy.deepcopy(before)
    for case in after.values():
        case["zones"]["Z008"]["sensitivity"]["inside_hours"] = 2900
        case.update(
            hvac_kwh=1145.0,
            hvac_peak_hour_kw=3.15,
            radiant=dict(
                source_kwh=400.0,
                hot_water_kwh=400.0,
                radiation_kwh=280.0,
                surface_kwh=330.0,
                pump_kwh=1.6,
                error_kwh=50.0,
                failed_h=20,
                first_failed_hour=200,
                problems=["Surface radiation balance"],
                coil_overlap=dict(hours=[], same_step_count=0),
            ),
        )
    monkeypatch.setattr(control_result, "assess", lambda *a: ["base Z001 comfort"])
    rows, why = radiant_study.compare(before, after, {}, "Z008")
    assert why == [
        "base Z001 comfort",
        "base Z008 Surface radiation balance",
        "near_rating Z008 Surface radiation balance",
    ]
    assert rows["base"]["after_h"] == [2800, 2900]
    slot = dict(radiant=p, reasons=[*why, radiant_study.HOLD])
    trial = dict(index=1, zone="Z008", results=rows)
    water = dict(baseline=0, installed=False, trials=[trial], policy=cfg)
    study = dict(attempts=[{}, slot], selected=0, radiant=water)
    lines = []
    radiant_report.pages(
        study,
        lambda title, subtitle: lines.append(title),
        lambda y, x, vs, *a: lines.append(" ".join(vs)),
        lambda x, y, t, *a: lines.append(t),
        None,
        None,
    )
    text = " ".join(lines)
    radiant_report.verify(text, study)
    for name in (
        "2900",
        "50.000",
        "330.000",
        "Surface radiation balance",
        "Z001",
        radiant_report.HOLD,
    ):
        with pytest.raises(ValueError):
            radiant_report.verify(text.replace(name, "other", 1), study)


def test_skip_trials_when_the_baseline_has_no_cold_shortfall(monkeypatch):
    from bsa.roomair import control_checks

    monkeypatch.setattr(control_checks, "target_keys", lambda data: [])
    plan = dict(selected=0, attempts=[{}])
    trial = radiant_study.study(None, [], [], brief(policy()), plan, [{}], None)
    assert (
        len(plan["attempts"]) == 1 and trial["trials"] == [] and not trial["installed"]
    )
