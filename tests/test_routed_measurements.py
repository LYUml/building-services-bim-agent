"""Synthetic cooling logs. These values are never field evidence."""

import csv
from copy import deepcopy
import pytest

from bsa.plant import routed_measurements as m
from bsa.split_system import field


def test_registered_routed_measurement_reader():
    from bsa.coordination_tools import catalogue
    from bsa.mcp_worker import OPERATIONS

    assert "bsa.plant.routed_measurements.run" in OPERATIONS
    assert any(
        entry["mcp"] == "bsa_check_routed_measurements"
        and entry["cli"] == "bsa coordination check-routed-measurements"
        for entry in catalogue()
    )


def fixture():
    z = dict(
        rooms={
            "A": dict(
                id=123,
                target_lps=20,
                supply=["s", "t"],
                extract=["x"],
                traverse=[{} for _ in range(12)],
            )
        },
        ends={
            k: dict(
                uid="unique-" + k,
                target_lps=10 if k != "x" else 20,
                system="S" if k != "x" else "E",
            )
            for k in ("s", "t", "x")
        },
        circuits={
            k: dict(uid="unit", target_lps=20, ends=tags)
            for k, tags in [("S", ["s", "t"]), ("E", ["x"])]
        },
        fans={"a": dict(uid="unit", circuits=["S", "E"], clean_pa=28, loaded_pa=40)},
        criteria=dict(field.CRITERIA, total_rise_tolerance_pa=5),
    )
    spec = m.channel_map(z, "pin")
    spec.update(
        evidence="synthetic",
        source="Regressions only",
        filter_state="clean",
        interval_s=60,
        tolerance_s=0,
        conditions_confirmed=True,
        instruments="Synthetic",
        calibration_due="2020-01-02",
    )
    return z, spec


def log(tmp_path, spec, **changes):
    p = tmp_path / "instrument.csv"
    with p.open("w", newline="") as f:
        w = csv.writer(f)
        keys = [c["column"] for c in spec["channels"]]
        w.writerow(["timestamp", *keys])
        values = {
            k: 24
            if k.endswith("_c")
            else 0.15
            if k.endswith("_ms")
            else 28
            if k.endswith("_pa")
            else 10
            if k in ("end/s/flow_lps", "end/t/flow_lps")
            else 20
            for k in keys
        }
        for i, row in enumerate([values, dict(values, **changes)]):
            w.writerow([f"2020-01-01T10:0{i}:00", *[row[k] for k in keys]])
    return p


def test_synthetic_and_measured_are_separate(tmp_path):
    z, s = fixture()
    result = m.review(z, "pin", log(tmp_path, s), s)
    assert result["status"] == "pending" and result["numerical"] == "within_screen"
    assert result["evidence"] == "synthetic" and result["log"]["timestamps"] == 2
    assert result["log"]["simultaneous"]["cooling"]["A"]["samples"] == 2
    assert not result["failures"]
    s["filter_state"] = "loaded"
    assert "fan/a/total_pa" in m.review(z, "pin", log(tmp_path, s), s)["failures"]
    loaded = m.review(z, "pin", log(tmp_path, s, **{"fan/a/total_pa": 40}), s)
    assert loaded["failures"]["fan/a/total_pa"]["outside"] == 1


def test_false_room_total_does_not_hide_misdistribution(tmp_path):
    z, s = fixture()
    faulty = log(tmp_path, s, **{"end/s/flow_lps": 0, "end/t/flow_lps": 20})
    result = m.review(z, "pin", faulty, s)
    assert result["status"] == result["numerical"] == "fail"
    assert set(result["failures"]) == {"end/s/flow_lps", "end/t/flow_lps"}
    assert not result["checks"]["room/A"]["outside"]
    assert (
        result["failures"]["end/s/flow_lps"]["worst"]["time"] == "2020-01-01T10:01:00"
    )


@pytest.mark.parametrize(
    "change,check",
    [
        ({"end/x/flow_lps": 17}, "room/A"),
        ({"unit/E/flow_lps": 23}, "tree/E"),
        ({"unit/S/flow_lps": 21.5, "unit/E/flow_lps": 18.5}, "fan/a/ports"),
        (
            {"end/s/flow_lps": 11, "end/t/flow_lps": 11, "end/x/flow_lps": 18},
            "fan/a/ends",
        ),
        ({f"A/{i}/speed_ms": 0.5 for i in (1, 5, 10)}, "room/A/distribution"),
    ],
)
def test_defects_at_matching_times(tmp_path, change, check):
    z, s = fixture()
    r = m.review(z, "pin", log(tmp_path, s, **change), s)
    assert check in r["failures"] and r["status"] == "fail"


@pytest.mark.parametrize(
    "channel",
    ["A/8/temperature_c", "unit/S/flow_lps", "end/t/flow_lps", "fan/a/total_pa"],
)
def test_blanks_are_not_zeros(tmp_path, channel):
    z, s = fixture()
    r = m.review(z, "pin", log(tmp_path, s, **{channel: ""}), s)
    assert r["numerical"] == "pending"
    assert not r["failures"] and "Missing samples" in r["pending"]


@pytest.mark.parametrize(
    "field_name,value",
    [("station_id", "wrong"), ("unit", "degC"), ("target", "elsewhere")],
)
def test_same_names_do_not_substitute_for_station_identity(tmp_path, field_name, value):
    z, s = fixture()
    record = log(tmp_path, s)
    s["channels"][0][field_name] = value
    with pytest.raises(ValueError):
        m.review(z, "pin", record, s)


def test_reissued_template_is_a_new_basis(tmp_path):
    z, s = fixture()
    record = log(tmp_path, s)
    with pytest.raises(ValueError, match="match"):
        m.review(z, "another", record, s)
    changed = deepcopy(z)
    changed["ends"]["s"]["target_lps"] = 11
    with pytest.raises(ValueError, match="match"):
        m.review(changed, "pin", record, s)
    for bad in (dict(source=None), dict(evidence=""), dict(filter_state="uncertain")):
        with pytest.raises(ValueError):
            m.review(z, "pin", record, dict(s, **bad))
