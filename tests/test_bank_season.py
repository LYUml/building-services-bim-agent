"""Safety checks for the optional seasonal branch heat controller."""

from copy import deepcopy
import numpy as np
import pytest

from bsa.plant import (
    bank_season as season,
    bank_feedback,
    bank_control,
    banks,
    bank_annual,
    bank_sheet,
)
from bsa import drawing_document
from test_shared_annual import model, response, spec


def unit():
    m, b = model(), spec()
    p = banks.plan(m, b, [1, 2], heaters={"Z001"})
    bank = p["banks"][0]
    bank.update(
        trim_target={"Z001": 0.7},
        seasonal_trim={"Z001": dict(winter=0.15, summer=0.85)},
        reset="warmest",
    )
    return m, b, bank


def test_calendar_and_drawing_follow_load_band():
    m, b, bank = unit()
    text = bank_control.model(m["zones"], [bank], b, [45, 6, 1, 450])
    line = "IF (Month >= 5) && (Month <= 9)"
    assert text.count(line) == 1
    assert (
        text.index(line)
        < text.index("SET WantZ001 = 23.85000000")
        < text.index("SET WantZ001 = 23.15000000")
    )
    assert "SET WantZ001 = 23.70000000" not in text
    settings = season.registers([bank], b["loads"])
    doc = bank_sheet.controls(
        m,
        dict(rooms=m["zones"]),
        dict(banks=[bank], annual=response([bank], True), seasonal_c=settings),
    )
    drawing_document.validate(doc)
    assert any(
        "Oct-Apr 23.15 C / May-Sep 23.85 C" in e.get("text", "")
        for e in doc["entities"]
    )
    assert season.registers([bank], dict(heat_c=19, cool_c=24)) == {
        "Z001": [19.75, 23.25]
    }


@pytest.mark.parametrize(
    "bad",
    [
        dict(winter=-1),
        dict(summer=2),
        dict(winter=True),
        dict(summer=True),
        dict(winter=0.7),
        dict(summer=0.69),
        dict(autumn=0.5),
        dict(winter=float("nan")),
    ],
)
def test_band_constraint(bad):
    _, _, bank = unit()
    bank["seasonal_trim"]["Z001"].update(bad)
    with pytest.raises(ValueError, match="Invalid seasonal"):
        season.validate(bank)


def test_missing_or_mismatched_heater():
    _, _, bank = unit()
    bank["network"]["nodes"]["HT001A"]["room"] = "Z002"
    with pytest.raises(ValueError, match="Z001"):
        season.validate(bank)


def test_occupied_reversal_both_speeds_and_data(monkeypatch):
    s = spec()["simulation"]

    def val(*args):
        return np.array([1, -1, 0.12, 1])

    monkeypatch.setattr(
        season.annual, "pmv_ppd", lambda db, *args: (db, np.array([9.0] * len(db)))
    )
    month = np.array([4, 5, 9, 10])
    hour = np.array([10, 9, 17, 18])

    def evidence():
        return season.discomfort(month, hour, val, "Z001", s)

    a = evidence()
    assert a == dict(
        winter=[dict(warm=1, cold=0)] * 2, summer=[dict(warm=0, cold=1)] * 2
    )
    assert season.reversal(a)
    a["winter"][1] = dict(warm=0, cold=1)
    assert not season.reversal(a)
    monkeypatch.setattr(season.annual, "pmv_ppd", lambda db, *args: (db * np.nan, db))
    with pytest.raises(ValueError, match="Unavailable"):
        evidence()
    hour[0] = 20
    with pytest.raises(ValueError, match="No occupied"):
        evidence()


def comparison():
    r = dict(
        unit="AH-A",
        people=3,
        supply_lps=45,
        outdoor_lps=15,
        trim_w=500,
        trim_kwh=30,
        unmet_h=2,
        comfort=dict(inside_hours=110),
        sensitivity=dict(inside_hours=90),
    )
    base = dict(
        zones=dict(a=r, b=deepcopy(r), c=dict(deepcopy(r), unit="AH-B")),
        hvac_peak_hour_kw=10,
        hvac_kwh=350,
        min_comfort=0.9,
        min_sensitivity=0.8,
        status="pass",
    )
    trial = deepcopy(base)
    trial["hvac_kwh"] = 349
    return (
        base,
        trial,
        [dict(rooms=["a", "b"], seasonal_trim={"a": True}), dict(rooms=["c"])],
    )


def test_outside_branch_and_local_allowances_are_different():
    a, b, units = comparison()
    b["zones"]["a"]["comfort"]["inside_hours"] += 20
    b["zones"]["b"]["sensitivity"]["inside_hours"] -= 1
    b["zones"]["c"]["trim_kwh"] += 0.005
    d = season.compare(a, b, units)
    assert not d["holds"] and d["rooms"]["b"]["inside_h"] == [0, -1]
    b["zones"]["b"]["sensitivity"]["inside_hours"] -= 1
    b["zones"]["c"]["trim_kwh"] += 0.11
    assert season.compare(a, b, units)["holds"] == ["b", "c"]
    b["zones"]["c"]["trim_kwh"] = 30
    b["zones"]["c"]["comfort"]["inside_hours"] -= 1
    b["zones"]["a"]["unmet_h"] += 0.01
    assert season.compare(a, b, units)["holds"] == ["a", "b", "c"]


@pytest.mark.parametrize(
    "field", ["unit", "people", "supply_lps", "outdoor_lps", "trim_w"]
)
def test_duty_is_fixed(field):
    a, b, units = comparison()
    b["zones"]["c"][field] = 99
    with pytest.raises(ValueError, match="changed c"):
        season.compare(a, b, units)


def test_aggregate_limits_and_missing_scope():
    a, b, units = comparison()
    b.update(min_comfort=0.89, hvac_kwh=352, hvac_peak_hour_kw=10.2, status="fail")
    assert season.compare(a, b, units)["holds"] == [
        "worst_room",
        "peak",
        "service",
        "energy",
    ]
    del b["zones"]["c"]
    with pytest.raises(ValueError, match="scope"):
        season.compare(a, b, units)


@pytest.mark.parametrize("loss", [0, 2])
def test_seasonal_fallback_and_input_preservation(tmp_path, monkeypatch, loss):
    m, b = model(), spec()
    plan = banks.plan(m, b, [1, 2])
    saved = deepcopy(plan)

    def run(path, rooms, units, *args):
        path.mkdir()
        result = response(units, path.name in {"modulate", "seasonal"})
        result.update(hvac_peak_hour_kw=9)
        for r in result["zones"].values():
            r.update(
                outdoor_lps=10,
                comfort=dict(r["comfort"], inside_hours=99),
                sensitivity=dict(r["sensitivity"], inside_hours=91),
            )
        if path.name == "seasonal":
            result["hvac_kwh"] -= 20
            result["zones"]["Z002"]["sensitivity"]["inside_hours"] -= loss
        return result

    monkeypatch.setattr(bank_annual, "run", run)
    monkeypatch.setattr(
        season.sqlite3,
        "connect",
        lambda *args, **kw: type("Connection", (), {"close": lambda self: None})(),
    )
    monkeypatch.setattr(season.annual, "series", lambda con: (1, 2, 3))
    monkeypatch.setattr(
        season,
        "discomfort",
        lambda *args: dict(
            winter=[dict(warm=1, cold=0)], summer=[dict(warm=0, cold=1)]
        ),
    )
    result, record = bank_feedback.compare(m, b, [1, 2], plan, tmp_path / "research")
    assert record["selected"] == ("modulate" if loss else "seasonal")
    assert record["attempts"]["seasonal"]["parent"] == "modulate"
    assert record["attempts"]["seasonal"]["effect"]["holds"] == (
        ["Z002"] if loss else []
    )
    assert ("seasonal_trim" in result["banks"][0]) == (loss == 0)
    assert plan == saved and record["search_policy"] == season.POLICY


@pytest.mark.parametrize(
    "fault", ["heating", "air", "power", "comfort", "scope", "peak"]
)
def test_equal_minima_do_not_clear_reopened_zone_changes(fault):
    ref, _, _ = comparison()
    for z in ref["zones"].values():
        z.update(heat_unmet_h=1, cool_unmet_h=1, min_on_lps=19)
    ref["zones"]["a"]["sensitivity"]["inside_hours"] = 80
    actual = deepcopy(ref)
    t = actual["zones"]["b"]
    t["supply_lps"] += 0.000005
    bank_feedback.check_rooms(ref, actual)
    if fault == "scope":
        del actual["zones"]["c"]
    elif fault == "peak":
        actual["hvac_peak_hour_kw"] += 0.1
    elif fault == "heating":
        t.update(heat_unmet_h=2, cool_unmet_h=0)
    elif fault == "air":
        t["min_on_lps"] -= 0.2
    elif fault == "power":
        t["trim_kwh"] += 0.2
        actual["zones"]["a"]["trim_kwh"] -= 0.2
    elif fault == "comfort":
        t["sensitivity"]["inside_hours"] -= 1
    with pytest.raises(ValueError, match="changed after native"):
        bank_feedback.check_rooms(ref, actual)
