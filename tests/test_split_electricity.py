"""Independent unit checks for thermal duty, end uses and coincident demand."""

from copy import deepcopy

import numpy as np
import pytest

from bsa.roomair import annual, electricity, controls
from bsa.split_system import revision


RULE = dict(
    method="constant_effective_cop",
    heating_cop=2,
    cooling_cop=3,
    source="Test comparison, idealised effective coefficients",
)


def data():
    month = np.repeat(
        np.arange(1, 13),
        np.array([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]) * 24,
    )
    h, c = np.zeros((2, 8760))
    h[0] = 10
    c[77] = 12
    h[-1] = 4
    source = np.zeros((6, 8760))
    source[1, 0] = 9
    source[2, 77] = 6
    source[3, 77] = 1.5
    source[4, -1] = 11
    source[5, 77] = 1
    source[0] = source[1:].sum(axis=0)
    return [dict(electricity_basis=RULE.copy()), month, h, c, {"test": "raw"}, source]


@pytest.mark.parametrize(
    "bad",
    [
        {"heating_cop": True},
        {"cooling_cop": 0},
        {"heating_cop": np.inf},
        {"cooling_cop": np.nan},
        {"source": " "},
        {"source": 3},
        {"method": "curve"},
        {"fans_included": True},
    ],
)
def test_invalid_authority(bad):
    with pytest.raises(ValueError, match="effective COP"):
        electricity.validate(dict(electricity_basis={**RULE, **bad}))


def test_heating_cooling_fans_and_lights_have_distinct_peaks():
    args = data()
    original = args[-1].copy()
    use, meters, evidence = electricity.estimate(*args)
    assert evidence["hvac_peak_hour_kw"] == 5.5
    assert evidence["peak_hour_ending"] == 78
    assert evidence["hourly_hvac_kwh"][0] == 5
    assert evidence["hourly_hvac_kwh"][-1] == 2
    assert sum(evidence["hourly_hvac_kwh"]) == 12.5
    assert use[0].max() == 13
    assert use[0].sum() == 24.5
    assert meters[annual.METERS[0]]["monthly_kwh"] == [11.5] + [0] * 10 + [13]
    assert all(sum(m["monthly_kwh"]) == m["kwh"] for m in meters.values())
    assert evidence["engine_electricity"] == dict(
        meters=args[4],
        hvac_kwh=16.5,
        hvac_peak_hour_kw=9,
        total_kwh=28.5,
        peak_hour_kw=11,
    )
    assert np.array_equal(args[-1], original)
    assert electricity.service(10, 12, 2, 3, 1.5, 3) == 13.5


def test_no_negative_or_truncated_thermal_credit():
    args = data()
    for empty in [np.full(8760, -1.0), np.full(8760, np.nan), np.zeros(8759)]:
        args[2] = empty
        with pytest.raises(ValueError, match="nonnegative"):
            electricity.estimate(*args)


def test_incompatible_costs_stop_selection_and_revision():
    a = dict(zones={}, hours=8760, shgc=0.35)
    b = dict(a, electricity_basis=RULE)
    with pytest.raises(ValueError, match="scope"):
        controls.assess({"base": a}, {"base": b}, {})
    brief = dict(split={"low_tap_reach": True}, simulation={"epw_sha256": "same"})
    current = deepcopy(brief)
    current["simulation"]["electricity_basis"] = RULE
    with pytest.raises(ValueError, match="electricity basis"):
        revision.plan({}, current, [], dict(model={}, brief=brief))


def test_report_checks_hourly_peak_and_authority():
    case = dict(
        electricity_basis=RULE,
        hvac_kwh=15.67,
        hvac_peak_hour_kw=4.257,
        peak_hour_ending=1887,
        total_kwh=77,
        engine_electricity=dict(hvac_kwh=21.66, hvac_peak_hour_kw=6.12, total_kwh=114),
    )
    fields = [
        electricity.TITLE,
        electricity.authority(RULE),
        RULE["source"],
        *electricity.fields("Proposed", case),
    ]
    content = " ".join(fields)
    electricity.verify_report(content, {"base": case})
    for bad in ["4.257", "1887", RULE["source"], "21.66", "114.00"]:
        with pytest.raises(ValueError):
            electricity.verify_report(content.replace(bad, ""), {"base": case})
