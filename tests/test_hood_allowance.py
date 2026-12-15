"""Conservative hood travel checks for the dedicated air paths."""

import json
from pathlib import Path
import math

import pytest

from bsa.split_system import hood_allowance as allowance
from bsa.split_system import outdoor_air as air
from bsa.split_system import outdoor_sheets as sheets


def project():
    path = (
        Path(__file__).resolve().parents[1]
        / "benchmarks/independent-hvac/direct-ventilation.json"
    )
    cfg = json.loads(path.read_text())
    cfg["hood_tolerance_m"] = 0.02
    return dict(
        ifc=dict(scope={}),
        limits=dict(free_m=2.1),
        loads=dict(rho=1.2),
        simulation=dict(operating_hours=[10]),
        room_program={},
        split=dict(whole_window=True, all_storeys=True, balanced_ventilation=cfg),
    )


@pytest.mark.parametrize("t", [0, -0.1, float("nan"), True, "0.05"])
def test_travel_must_be_positive_and_finite(t):
    b = project()
    b["split"]["balanced_ventilation"]["hood_tolerance_m"] = t
    with pytest.raises(ValueError):
        air.parameters(b)


def test_count_each_hood_once_and_keep_declared_separations():
    b = project()
    c = b["split"]["balanced_ventilation"]
    for _ in range(2):
        limits, _ = air.parameters(b)
        assert limits["minimum_weather_spacing_m"] == pytest.approx(
            c["minimum_weather_spacing_m"] + 0.04
        )
        assert limits["minimum_discharge_spacing_m"] == pytest.approx(
            c["minimum_discharge_spacing_m"] + 0.02
        )
    assert c["minimum_weather_spacing_m"] == 3.1


def inputs(end=3.16, unit=2.03):
    def item(mode, x):
        hood = "H" + mode
        return dict(
            entry=dict(hood=hood, fan="F" + mode, code=mode),
            network=dict(
                nodes={hood: dict(xyz=[x, 0, 0])},
                ducts={"D" + hood: dict(gradient=1.2, m=0.55)},
            ),
            duty=dict(balance_pa=2.2),
        )

    pair = dict(a=item("S", 0), b=item("X", end))
    sources = {
        name: dict(xyz=[x, 0, 0], cooling_lwa=50)
        for name, x in (("HS", 0), ("HX", end), ("ODU", -unit))
    }
    survey = dict(
        receivers=[
            dict(id="window", level="L", nearest_xyz={k: [0, 2, 0] for k in sources})
        ]
    )
    cfg = project()["split"]
    cfg.update(window_dba=55, far_field_m=1, directivity=2)
    return survey, sources, pair, cfg


def test_recombine_equipment_and_both_moving_hoods_at_the_same_window():
    survey, sources, pair, limits = inputs()
    result = allowance.assess(survey, sources, pair, limits, 0.02)
    d = [2 - 0.02, math.hypot(3.16, 2) - 0.02, math.hypot(2.03, 2)]
    expected = 39 + 10 * math.log10(2 * sum(1 / x**2 for x in d))
    assert result["noise"]["worst_dba"] == pytest.approx(expected)
    assert result["least_balance_pa"] == pytest.approx(2.176)
    assert result["hood_spacing_m"] == pytest.approx(3.12)
    assert result["discharge_spacing_m"] == pytest.approx(2.01)
    assert result["spools"]["b"]["maximum_length_m"] == pytest.approx(0.57)
    assert result["spools"]["a"]["minimum_length_m"] == pytest.approx(0.53)
    survey["hood_allowance"] = result
    assert allowance.governing(survey) == result["noise"]
    assert allowance.summary(survey)["hood_allowance"]["peak_dba"] == pytest.approx(
        expected
    )
    assert "20 mm" in sheets.setout(dict(noise=survey))[0]
    assert not allowance.summary({}) and not sheets.setout(dict(noise={}))


@pytest.mark.parametrize(
    "case", ["hood", "discharge", "length", "trim", "noise", "near"]
)
def test_nominal_compliance_can_fail_under_placement_error(case):
    survey, sources, pair, limits = inputs(
        end=3.11 if case == "hood" else 3.16, unit=2.01 if case == "discharge" else 2.03
    )
    if case == "length":
        pair["a"]["network"]["ducts"]["DHS"]["m"] = 0.159
    elif case == "trim":
        pair["b"]["duty"]["balance_pa"] = 0.02
    elif case == "noise":
        nominal = allowance.assess(survey, sources, pair, limits, 0)
        limits["window_dba"] = nominal["noise"]["worst_dba"] + 0.001
    elif case == "near":
        limits["far_field_m"] = 1.99
    allowance.assess(survey, sources, pair, limits, 0)
    with pytest.raises(ValueError):
        allowance.assess(survey, sources, pair, limits, 0.02)
