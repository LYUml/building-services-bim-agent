import json
from pathlib import Path
import runpy

import pytest

from bsa.split_system import performance as air, low_speed, layout

ROOT = Path(__file__).resolve().parents[1] / "benchmarks"
judge = runpy.run_path(str(ROOT / "low-speed/judge.py"))


def brief():
    b = json.loads((ROOT / "operating/brief.json").read_bytes())
    b["split"]["low_fan_network"] = True
    b["low_fan"] = air.LOW
    return b


def test_retrospective_is_separate_from_the_original_score():
    result = json.loads((ROOT / "low-speed/retrospective.json").read_bytes())
    original = json.loads((ROOT / "operating/standalone.json").read_bytes())
    assert not result["paired_credit"] and not result["site_verified"]
    assert (
        result["chart_samples"]
        == sum(len(s) for s in air.LOW["samples"].values())
        == 29
    )
    for test, initial in zip(result["cases"], original["reissues"], strict=True):
        assert test["original_plan"] == initial["plan_sha256"]
        assert test["previous"]["rated"] == pytest.approx(initial["quality"])
        assert test["previous"]["quality"] < test["proposed"]["quality"]
        assert test["previous"]["avg_cover"] < test["proposed"]["avg_cover"]
        assert test["proposed"]["dba"] == pytest.approx(test["previous"]["dba"])
        assert (
            test["previous"]["checks"]
            == test["proposed"]["checks"]
            == initial["checks"] + 8 * initial["rooms"]
        )
        record = test["readback"]
        assert test["visual"]["reviewed"] and test["revit_exit"] == 0
        assert (
            not record["review"]
            and not record["checks_failed"]
            and not record["field_verified"]
        )
        assert record["pages"] == initial["pages"] + 2
        assert record["editable"] == initial["editable"]
        assert len(record["dwgs"]) == len(initial["dwgs"])
        assert record["physical_edges"] + record["pipe_edges"] == 10 * initial["rooms"]


@pytest.mark.parametrize(
    "index,terminal",
    [(0, "TMRA"), (0, "TMS20"), (1, "TMRA"), (1, "TMS20"), (2, "TMRA"), (3, "TMRA")],
)
def test_shared_trim_and_pressure_at_low_flow(index, terminal):
    b = brief()
    device = b["devices"][index]
    for span in b["split"]["spans_m"]:
        fan = air.air(device, span, b, model=terminal)
        data = fan["low_fan"]
        assert data["status"] == "modelled" and not data["field_verified"]
        assert data["loaded"]["lps"] < data["clean"]["lps"] < fan["target_lps"]
        item = dict(
            indoor=device[0],
            mm=device[8],
            terminal=terminal,
            trim_pa=fan["trim_pa"],
            lps=device[5],
        )
        ref = judge["operating"](item, dict(span_m=span), b)
        for mode in ("clean", "loaded"):
            point = data[mode]
            assert point["fan_pa"] == pytest.approx(point["loss_pa"])
            for prop, value in ref[mode].items():
                assert point[prop] == pytest.approx(value, abs=1e-7)
        assert (
            layout.reduced_radius(fan, [4.1, 4.2], b["split"])
            == data["loaded"]["t50_m"]
        )
        assert layout.reduced_radius(fan, [4.1, 4.2], {}) == 4.1


def test_unbounded_speed_keeps_the_issue_open(monkeypatch):
    b = brief()
    monkeypatch.setitem(air.LOW["samples"], "fan25", [[121, 21.3], [125, 18.49]])
    row = air.air(b["devices"][0], 1.84, b, model="TMS20")
    low = row["low_fan"]
    assert low["clean"] is not None and low["loaded"] is None
    assert low_speed.sheet_value(row) == "Check" and low_speed.status(low) == "Outside"
    with pytest.raises(ValueError, match="operating point"):
        layout.reduced_radius(row, [3.2], b["split"])


def test_missing_inputs_and_edited_low_pressure_stop_selection():
    b = brief()
    b["low_fan"] = {}
    with pytest.raises(ValueError, match="pinned"):
        layout.resolve({}, b)
    b["split"]["low_tap_reach"] = False
    with pytest.raises(ValueError, match="low_tap_reach"):
        layout.resolve({}, b)


def test_issue_reports_the_low_network_separately_from_the_rated_values():
    b = brief()
    fan = air.air(b["devices"][0], 1.84, b, model="TMS20")
    low = fan["low_fan"]
    for label in ("clean", "loaded"):
        low[label].update(coverage=0.80, reach_review=True)
    assert low_speed.status(low) == "Check"
    rows = {"Z001": dict(air=fan)}
    text = low_speed.TITLE + " " + " ".join(low_speed.fields("Z001", low))
    low_speed.verify_report(text, rows)
    with pytest.raises(ValueError, match="row"):
        low_speed.verify_report(text.replace(low_speed.sheet_value(fan), "122.0"), rows)
