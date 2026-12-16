"""Cold weather screen and explicit selection authority."""

from copy import deepcopy
from datetime import datetime, timedelta
import hashlib
import pytest

from bsa.field import physics
from bsa.split_system import winter, winter_weather as wx


@pytest.mark.parametrize(
    "t,dew,p,expected",
    [
        (25, 14, 101325, 17.96152),
        (23, 23, 97700, 23),
        (3, -6, 97600, -0.72730),
        (-7, -9.6, 97214, -7.82253),
    ],
)
def test_dew_to_wet(t, dew, p, expected):
    v = physics.GetTWetBulbFromTDewPoint(t, dew, p)
    assert v == pytest.approx(expected, abs=1e-5)
    assert dew <= v <= t
    h = physics.GetHumRatioFromTWetBulb(t, v, p)
    assert h == pytest.approx(
        physics.GetHumRatioFromVapPres(physics.GetSatVapPres(dew), p), abs=2e-8
    )


@pytest.mark.parametrize(
    "t,dew,p",
    [
        (5, 6, 101325),
        (-101, -102, 101325),
        (30, 10, 100),
        (-7, -8, float("inf")),
        (float("nan"), 0, 101325),
    ],
)
def test_invalid(t, dew, p):
    with pytest.raises(ValueError):
        physics.GetTWetBulbFromTDewPoint(t, dew, p)


def sample(tmp_path, bad=False):
    data = ["LOCATION,S,,,,,47,8,1,450"] + ["header"] * 7
    for i in range(8760):
        time = datetime(2025, 1, 1) + timedelta(hours=i)
        t, dew, p = {
            0: (-7, -9.6, 999999 if bad else 97214),
            5: (-8.6, -10, 97228),
            6: (-7, -7.9, 97705),
            7: (-22, -25, 97705),
        }.get(i, (12, 10, 97200))
        data.append(
            f"2025,{time.month},{time.day},{time.hour + 1},0,?,{t},{dew},80,{p}"
        )
    path = tmp_path / "station.epw"
    path.write_text("\n".join(data))
    sim = dict(
        operating_hours=[6, 7, 8],
        epw_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
    )
    b = dict(
        simulation=sim, loads=dict(heat_c=23, cold_c=-7), split=dict(low_tap_reach=True)
    )
    return b, path


def test_separate_design_operating_and_off_hours(tmp_path):
    b, path = sample(tmp_path)
    assert wx.prepare(b, path) == b
    q = dict(chart="4D133740", zone="Z002", load_w=1615, indoor_db_c=23, rated_w=3200)
    study = dict(circuits={"Z008": q}, outdoor_db_c=-7, margin=1.1)
    evidence = wx.screen(b, study, path)
    assert evidence["design_match_count"] == 2
    assert evidence["design_operating_match_count"] == 1
    assert evidence["minimum_at_design"]["hour_ending"] == 1
    assert evidence["valid_cold_operating_h"] == 3
    r = evidence["circuits"]["Z008"]
    assert r["governing"]["hour_ending"] == 6
    assert r["governing"]["balance_w"] == pytest.approx(-2.47, abs=0.1)
    assert r["outside_chart_h"] == 1
    assert r["unfactored_shortfall_h"] == r["colder_than_design_shortfall_h"] == 1
    assert r["within_design_reserve_shortfall_h"] == 0
    text = []
    wx.pages(
        evidence,
        lambda *a: text.extend(a),
        lambda y, x, t, *a: text.extend(t),
        lambda x, y, t, *a: text.append(t),
        None,
        None,
    )
    wx.verify_report(" ".join(text), evidence)
    for label in ("-8.60", "-9.02", "3 valid", "Steady heat"):
        with pytest.raises(ValueError, match="sensitivity"):
            wx.verify_report(" ".join(text).replace(label, "stale"), evidence)


def test_requested_coincident_selection_preserves_original(tmp_path):
    b, path = sample(tmp_path)
    b["split"]["winter_duty"] = dict(
        method=wx.METHOD, basis="assumption", source="Trial"
    )
    original = deepcopy(b)
    with pytest.raises(ValueError, match="weather"):
        wx.prepare(b, None)
    result = wx.prepare(b, path)
    assert b == original
    assert result["split"]["winter_duty"]["wet_bulb_c"] == pytest.approx(
        -7.82253, abs=1e-5
    )
    winter.validate(result)
    b["loads"]["cold_c"] = -7.01
    with pytest.raises(ValueError, match="exact"):
        wx.prepare(b, path)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="hash"):
        wx.prepare(b, path)


def test_absent_station_pressure_stays_unverified(tmp_path):
    b, path = sample(tmp_path, bad=True)
    assert wx.samples(path, b)[2] == [dict(hour_ending=1, operating=False, dry_c=-7)]
    b["split"]["winter_duty"] = dict(
        method=wx.METHOD, basis="assumption", source="Trial"
    )
    with pytest.raises(ValueError, match="pressure"):
        wx.prepare(b, path)
