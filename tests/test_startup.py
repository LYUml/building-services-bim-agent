"""Check source authority, thermal meter evidence and startup selection."""

from copy import deepcopy

import numpy as np
import pytest

from bsa.roomair import controls, preheat, startup


def task():
    return dict(
        loads=dict(heat_c=23, cool_c=24),
        simulation=dict(
            operating_hours=list(range(6, 19)),
            awake_hours=list(range(9, 18)),
            electricity_basis={},
        ),
        control_study=dict(
            heating_c=[],
            preheat=dict(
                hours_ending=[6, 7, 8], heating_c=[23.9], max_extra_peak_kw=0.1
            ),
        ),
    )


def test_steps_are_optional_brief_authority_not_a_thermostat_default():
    b = task()
    slots = np.arange(1, 25)
    assert startup.choices(b) == [23.9]
    b["_preheat"] = {"ROOM": 23.2}
    with pytest.raises(ValueError, match="Unauthorised"):
        preheat.temperatures(b, "ROOM", slots, 23)
    b["control_study"]["preheat"].update(refine_step_c=0.2)
    preheat.validate(b)
    assert startup.choices(b) == [23.9, 23.2, 23.4, 23.6, 23.8]
    assert (
        preheat.temperatures(b, "ROOM", slots, 23).tolist()
        == [23] * 5 + [23.2] * 3 + [23] * 16
    )
    b["control_study"]["preheat"]["heating_c"] = [23.4, 23.8]
    assert startup.choices(b) == [23.4, 23.8, 23.2, 23.6]


@pytest.mark.parametrize(
    "step", [0, False, 0.1, 0.005, 0.9, 2, None, "0.2", float("nan"), float("inf")]
)
def test_steps_outside_study_limits(step):
    b = task()
    b["control_study"]["preheat"].update(refine_step_c=step)
    with pytest.raises(ValueError, match="preheat"):
        preheat.validate(b)


def meters():
    hour = np.tile(np.arange(1, 25), 365)
    heat = np.zeros(8760)
    cool = heat.copy()
    heat[[4, 5, 7, -17, -1]] = 3600000
    cool[[4, 5, 8, -17, -16]] = 7200000
    return hour, heat, cool, [6, 7, 8]


def test_no_midnight_wrap_or_out_of_window_mix():
    row = startup.observe(*meters())
    assert row == dict(
        mixed_h=2,
        year_mixed_h=3,
        mixed_hour_ending=[6, 8744],
        first_occupied_cooling_days=2,
        heating_thermal_kwh=3,
        cooling_thermal_kwh=4,
    )


@pytest.mark.parametrize("i,bad", [(0, 0), (1, -1), (2, float("nan"))])
def test_bad_clock_or_thermal_energy(i, bad):
    args = meters()
    args[i][0] = bad
    with pytest.raises(ValueError, match="coil evidence"):
        startup.observe(*args)


def study():
    def conditions():
        return dict(
            startup={"Z007": startup.observe(*meters())},
            hours=8760,
            total_kwh=100,
            hvac_peak_hour_kw=2,
            peak_hour_kw=3,
            warnings=[],
            shgc=0.35,
            zones={
                "Z007": dict(
                    heat_c=23,
                    unmet_heating_h=0,
                    unmet_cooling_h=0,
                    unmet_pass=True,
                    comfort=dict(
                        status="pass", hours=100, inside_hours=93, unavailable_hours=0
                    ),
                    sensitivity=dict(
                        status="pass", hours=100, inside_hours=85, unavailable_hours=0
                    ),
                )
            },
        )

    initial = {k: conditions() for k in controls.MODES}
    cfg = task()["control_study"]
    cfg.update(max_extra_kwh=4)
    safer = deepcopy(initial)
    for q in safer.values():
        q["total_kwh"] += 1
    return initial, safer, cfg


@pytest.mark.parametrize("mode", controls.MODES)
@pytest.mark.parametrize("counter", ["mixed_h", "year_mixed_h"])
def test_cheaper_change_needs_both_coil_checks_even_with_passing_comfort(mode, counter):
    initial, safer, cfg = study()
    cheaper = deepcopy(initial)
    cheaper[mode]["startup"]["Z007"][counter] += 1
    records = [
        dict(cases=controls.compact(q), reasons=controls.assess(initial, q, cfg))
        for q in (initial, cheaper, safer)
    ]
    assert records[1]["reasons"] == [mode + " Z007 heating and cooling"]
    assert controls.choose(records[:2], ["Z007"])[0] == 0
    assert controls.choose(records, ["Z007"])[0] == 2
    del cheaper[mode]["startup"]
    with pytest.raises(ValueError, match="Incomplete"):
        controls.assess(initial, cheaper, cfg)


def test_report_is_bound_to_both_trials_and_the_recorded_coil_energy():
    initial, safer, cfg = study()
    records = [dict(cases=controls.compact(q)) for q in (initial, safer)]
    records[1]["preheat"] = {"Z007": 23.2}
    d = dict(attempts=records, preheat_period="05-08")
    body = " ".join(
        [startup.TITLE, startup.header(d), *(" ".join(v) for v in startup.entries(d))]
    )
    startup.verify(" ".join(body.split()), d)
    for value in ("2 / 2", "3.0", "4.0", "Z007", "05-08"):
        with pytest.raises(ValueError, match="comparison"):
            startup.verify(" ".join(body.replace(value, "MISSING", 1).split()), d)
