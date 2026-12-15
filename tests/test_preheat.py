"""Startup must respect the occupied brief, the selection duty and the electrical cap."""

from copy import deepcopy
import json
from pathlib import Path

import numpy as np
import pytest

from bsa.roomair import comfort_hours, controls, control_report, design, preheat


@pytest.fixture
def brief():
    b = json.loads(
        (Path(__file__).parents[1] / "benchmarks/low-speed/brief.json").read_bytes()
    )
    b["simulation"].update(
        operating_hours=list(range(6, 19)),
        awake_hours=list(range(9, 18)),
        electricity_basis=dict(
            method="constant_effective_cop",
            heating_cop=2.75,
            cooling_cop=3,
            source="Test electricity",
        ),
    )
    b["loads"].update(heat_c=23, cool_c=24, latent_w_m2=0)
    b["room_program"] = {"uses": {}, "rooms": {}}
    b["control_study"] = dict(
        source="Regression",
        heating_c=[],
        max_extra_kwh=50,
        preheat=dict(heating_c=[23.5], hours_ending=[6, 7, 8], max_extra_peak_kw=0.1),
    )
    return b


@pytest.mark.parametrize(
    "field, value",
    [
        ("hours_ending", [5, 6, 7, 8]),
        ("hours_ending", [6, 7, 8, 9]),
        ("hours_ending", [6, 8]),
        ("hours_ending", [6, 7]),
        ("hours_ending", [True]),
        ("heating_c", [23]),
        ("heating_c", [24]),
        ("heating_c", [22.5]),
        ("heating_c", [23.615]),
        ("heating_c", [23.5, 23.5]),
        ("max_extra_peak_kw", float("nan")),
        ("max_extra_peak_kw", -1),
    ],
)
def test_reject_overlap_off_hours_and_unapproved_heat(brief, field, value):
    design.validate(brief)
    brief["control_study"]["preheat"][field] = value
    with pytest.raises(ValueError, match="reheat"):
        design.validate(brief)


def test_timing_setpoint_and_native_notes(brief):
    b = dict(brief, _preheat={"A": 23.5})
    with pytest.raises(ValueError, match="verified"):
        design.validate(b)
    table = []
    preheat.thermostats(lambda *a: table.append(a), b)
    assert table[1][6::2] == (23,) * 5 + (23.5,) * 3 + (23,) * 16
    assert table[2] == ("HVACTemplate:Thermostat", "AControl", "AStart", "", "", 24)
    assert preheat.temperatures(b, "B", np.arange(1, 25), 23) == 23
    assert design.sizing_heat({"key": "A"}, b) == 23.5
    assert design.sizing_heat({"key": "B"}, b) == 23
    assert design.heating({"key": "A"}, b) == 23
    assert "05-08 local at 23.5" in controls.note({"key": "A"}, b)
    assert "05-08" not in controls.note({"key": "B"}, b)
    assert "05-08 23.5" in control_report.label(
        "A", dict(heat_c=23, preheat={"period": "05-08", "heat_c": 23.5})
    )
    with pytest.raises(ValueError, match="Unauthorised"):
        preheat.thermostats(lambda *a: None, dict(brief, _preheat={"A": 23.8}))


def test_valid_unknown_and_overlapping_observations():
    awake = np.array([0, 1, 1, 1, 1, 1], bool)
    pmv = np.array([-1, -0.8, 0.6, np.nan, 0.01, -0.49])
    ppd = np.array([20, 22, 12, np.nan, 5, 10.1])
    t = np.full(6, 23)
    r = np.array([18, 18, 24, 23, 23, 22])
    h = np.array([1, 15, 50, 99, 50, 34])
    heat = np.array([1, 1, 1, 0, 0, 0])
    cool = np.array([1, 1, 0, 1, 0, 0])
    q = comfort_hours.analyse(
        awake,
        pmv,
        ppd,
        t,
        r,
        h,
        heat,
        cool,
        dict(comfort_fraction=0.8, pmv_limit=0.5, ppd_limit=10),
    )
    assert [q[k] for k in ("cold_h", "warm_h", "unknown_h", "shortfall_h")] == [
        2,
        1,
        1,
        3,
    ]
    assert q["cycling_both_h"] == 1 and q["inactive_h"] == 1 and q["dry_h"] == 1
    assert q["worst"]["hour_ending"] == 2 and q["colder_surfaces_h"] == 2
    assert q["worst"]["pmv"] == -0.8


def test_startup_is_selected_only_for_resolvable_cold_duty(brief):
    def zone():
        return dict(
            heat_c=23,
            unmet_pass=True,
            unmet_heating_h=0,
            unmet_cooling_h=0,
            comfort=dict(
                status="pass", hours=100, unavailable_hours=0, inside_hours=83
            ),
            sensitivity=dict(
                status="fail", hours=100, unavailable_hours=0, inside_hours=75
            ),
        )

    def evidence(k):
        return {"sensitivity": dict(cold_h=k, unknown_h=0, shortfall_h=5)}

    first = {
        mode: dict(
            hours=8760,
            zones={"A": zone(), "B": zone()},
            comfort_hours={"A": evidence(25), "B": evidence(2)},
            hvac_peak_hour_kw=2,
            total_kwh=1000,
            peak_hour_kw=3,
            shgc=0.35,
            warnings=[],
        )
        for mode in controls.MODES
    }
    assert preheat.candidates(first, ["A", "B"]) == ["A"]
    first["near_rating"]["comfort_hours"]["A"]["sensitivity"]["unknown_h"] = 1
    assert preheat.candidates(first, ["A"]) == []
    first["near_rating"]["comfort_hours"]["A"]["sensitivity"]["unknown_h"] = 0
    for q in first.values():
        q["zones"].pop("B")
        q["comfort_hours"].pop("B")
    trial = deepcopy(first)
    for q in trial.values():
        q["zones"]["A"]["sensitivity"].update(status="pass", inside_hours=82)
        q.update(hvac_peak_hour_kw=2.09, total_kwh=1027)
    config = brief["control_study"]
    records = [
        dict(cases=controls.compact(q), reasons=controls.assess(first, q, config))
        for q in (first, trial)
    ]
    records[1]["preheat"] = {"A": 23.5}
    winner, note = controls.choose(records, ["A"])
    assert winner == 1
    study = dict(
        attempts=records,
        selected=winner,
        heat_c={},
        reason=note,
        preheat=config["preheat"],
        preheat_period="05-08",
    )
    assert preheat.choice(study) == {"A": 23.5}
    assert controls.status(study)["changed"] == ["A"]
    body = " ".join(
        [
            preheat.TITLE,
            preheat.authority(study),
            *[" ".join(row) for row in preheat.rows(study)],
        ]
    )
    preheat.verify_report(body, study)
    with pytest.raises(ValueError):
        preheat.verify_report(body.replace("+0.090", "+0.000"), study)
    trial["near_rating"]["hvac_peak_hour_kw"] = 2.11
    records[1]["reasons"] = controls.assess(first, trial, config)
    assert records[1]["reasons"] == ["near_rating peak allowance"]
    assert controls.choose(records, ["A"])[0] == 0
