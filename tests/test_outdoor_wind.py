"""Project exposure diagnostics. Unit-hour counts are independent of dBA."""

import math
from itertools import product

import numpy as np
import pytest
import shapely as sh

from bsa.split_system import joint, wind, wind_option


def test_each_outlet_and_mode_can_be_protected():
    def duty(cool, heat):
        return dict(component_hours=cool + heat, cooling_hours=cool, heating_hours=heat)

    prior = duty(20, 70)
    for altered in (duty(24, 40), duty(10, 71)):
        assert wind_option.allowed(altered, prior, False)
        assert not wind_option.allowed(altered, prior, True)
    assert wind_option.allowed(duty(19, 70), prior, True)
    assert not wind_option.allowed(duty(20, 71), prior, False)


def test_invalid_station_records_remain_unknown(tmp_path, monkeypatch):
    epw = tmp_path / "weather.epw"
    # Isolate the speed and direction fields from the separate EPW calendar check.
    monkeypatch.setattr(wind.energy, "weather", lambda f, b: None)
    epw.write_text(
        "\n" * 8
        + "".join("," * 20 + r + "\n" for r in ("360,5", "999,5", "15,999", "x", "0,0"))
    )
    station = wind.station(epw, {})
    active = np.arange(8760) < 5
    out = wind.compare(0, station, active, ~active & False)
    assert out["operating_hours"] == 5
    assert out["component_hours"] == 1
    assert out["missing_during_operation"] == 3


def test_rotation_and_the_weather_from_convention():
    az = np.array([0, 90, 180, 360, 0, 45, 270, np.nan, 0, 90], dtype=float)
    speed = np.array([5, 6, 8, 10, 15, 6, 22, np.nan, 4, 9], dtype=float)
    cool = np.array([1, 0, 0, 0, 0, 1, 1, 1, 1, 1], dtype=bool)
    heat = np.array([0, 1, 1, 1, 0, 0, 0, 0, 0, 0], dtype=bool)
    r = wind.compare(0, (az, speed), cool, heat)
    assert r["component_hours"] == 2 and r["opposing_hours"] == 3
    assert r["cooling_hours"] == r["heating_hours"] == 1
    assert r["missing_during_operation"] == 1
    assert r["peak"] == dict(hour_of_year=4, speed_ms=10, from_deg=360, component_ms=10)
    r = wind.compare(90, (az, speed), cool, heat)
    assert r["component_hours"] == 2
    assert r["peak"]["hour_of_year"] == 10
    assert r["peak"]["component_ms"] == pytest.approx(9)
    # A coincident hour is counted once for the unit.
    assert wind.compare(0, (az, speed), cool | heat, heat)["component_hours"] == 2


@pytest.mark.parametrize("yaw", [0.41, 0.41 + math.pi])
def test_bearing_is_independent_of_the_indoor_hand(yaw):
    prod = wind.DATA["devices"]["FDXM25F9"]
    n = [math.sin(0.41), -math.cos(0.41), 0]
    ports = []
    items = {
        "O01": dict(comment=prod["outdoor"], angle=yaw, ports=ports, xyz=[0, 0, 1])
    }
    for line in ("L01", "G01"):
        offset = np.array([0, 0, 1]) - np.array(n) * prod["size_mm"][1] / 2000
        ports.append(dict(owners=[line], connected=True, xyz=offset))
        items[line] = dict(start=offset - 2 * np.array(n), end=offset)
    assert wind.direction(items, "O01", prod) == pytest.approx(180 - math.degrees(0.41))
    items["O01"]["angle"] += 0.2
    with pytest.raises(ValueError, match="face"):
        wind.direction(items, "O01", prod)
    ports[0]["connected"] = False
    with pytest.raises(ValueError, match="connection"):
        items["O01"]["angle"] = yaw
        wind.direction(items, "O01", prod)


def option(slot, hours, score, power):
    return dict(
        footprint=sh.box(slot, 0, slot + 0.7, 0.7),
        component_hours=hours,
        score=score,
        energy=np.array(power) * 10**3.5,
        ok=True,
    )


def test_minimum_exposure_requires_joint_geometry_and_all_windows():
    # The individually least-exposed racks collide. A second choice exceeds 55 dBA together.
    groups = [
        [option(1, 0, 77, [3, 6]), option(2, 4, 68, [4, 3]), option(3, 4, 72, [4, 3])],
        [option(1, 1, 70, [4, 4]), option(4, 2, 80, [3, 96]), option(5, 9, 79, [4, 2])],
    ]
    feasible = []
    for a, b in product(*groups):
        if joint.overlap(a, b):
            continue
        peak = 10 * math.log10(max(a["energy"] + b["energy"]))
        if peak <= 55:
            feasible.append(
                (
                    a["component_hours"] + b["component_hours"],
                    -(a["score"] + b["score"]) / 2 + peak,
                )
            )
    selected, info = joint.choose(groups, 55, minimize_wind=True)
    assert info["minimum_unit_hours"] == min(feasible)[0] == 5
    assert selected[0] is groups[0][2] and selected[1] is groups[1][0]
    assert info["search_complete"]
    groups[0][0]["component_hours"] = -1
    with pytest.raises(ValueError, match="hours"):
        joint.choose(groups, 55, minimize_wind=True)


def test_no_axes_or_report_is_not_confirmation():
    data = dict(units={}, reason="Axis convention unavailable")
    assert "Confirm" in wind.label("O001", data)
    with pytest.raises(ValueError, match="page"):
        wind.verify_report("unrelated", data)
    data["units"]["O001"] = dict(
        model="RXM25R9",
        operating_hours=1,
        opposing_hours=1,
        component_hours=1,
        heating_hours=1,
        cooling_hours=0,
        missing_during_operation=0,
        peak=None,
        discharge_deg=46,
    )
    text = (
        wind.TITLE
        + " "
        + " ".join(map(str, wind.fields("O001", data["units"]["O001"])))
    )
    wind.verify_report(text, data)
    with pytest.raises(ValueError, match="values"):
        wind.verify_report(text.replace("46.0", "47.0"), data)
