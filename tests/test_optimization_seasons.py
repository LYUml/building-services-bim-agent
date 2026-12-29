"""Test an explicit two-season decision space and independent native thermostat checks."""

from copy import deepcopy
from math import prod
import runpy
import sqlite3

import pytest

from bsa import workspace
from bsa.readback.codec import load_json

BENCHMARK = workspace.ROOT / "benchmarks" / "optimization"


def test_common_and_separate_cooling_studies(tmp_path, monkeypatch):
    from bsa.roomair.optimization import choices, zones

    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    prepare = runpy.run_path(str(BENCHMARK / "zoned.py"))["prepare"]
    folder = tmp_path / "seasonal"
    prepare(folder, seasonal=True)
    with pytest.raises(ValueError, match="one control study series"):
        prepare(tmp_path / "invalid", seasonal=True, low_static=True)
    for name, size in [("cooling-check", 10), ("seasonal", 384), ("seasonal-zones", 3200)]:
        study = load_json(folder / f"{name}.json")
        cfg = load_json(folder / f"{name}-config.json")
        choices.validate(cfg)
        rooms = [dict(key=f"Z{j:03d}") for j in range(1, 8)]
        zones.validate(cfg, rooms)
        expanded = zones.expand(cfg, cfg["options"])
        assert prod(len(options) for options in expanded.values()) == size
        assert study["policy"]["search"] == dict(method="exact", max_evaluations=size)
        assert cfg["options"]["heating"] == dict(base=22.8, warm=23)
        assert cfg["baseline"] == dict(heating="base", cooling="base", equipment="minimum")
    assert cfg["cooling_groups"]["warm_limit"] == ["Z005", "Z007"]
    decision = load_json(workspace.ROOT / "examples/optimization/dwelling-protect-totals.json")
    ref = decision["room_comfort"]["reference"]
    assert decision["room_comfort"]["checks"] == ["primary"]
    assert set(ref) == set(expanded) and all(ref[k] in expanded[k] for k in ref)
    assert {v for k, v in ref.items() if k.startswith("heating.")} == {"warm"}
    assert {v for k, v in ref.items() if k.startswith("cooling.")} == {"base"}
    assert [(r["metric"], r["op"], r["value"], r["unit"]) for r in decision["additional_constraints"]] == [
        ("awake_discomfort_h", "<=", 1866, "h"), ("sensitivity_discomfort_h", "<=", 2762, "h")]
    assert len(expanded) == 10 and len(cfg["options"]["cooling"]) == 5
    selected = zones.expand(cfg, cfg["baseline"])
    selected["cooling.remaining"] = "relaxed"
    selected["heating.Z005"] = "warm"
    brief, rank = choices.resolve(cfg, selected)
    assert rank == 0 and brief["_room_heat_c"] == {"Z005": 23}
    assert brief["_room_cool_c"] == {f"Z00{i}": 25.5 for i in (1, 2, 3, 4, 6)}


def test_matched_controls_depend_on_recorded_temperatures_not_candidate_numbers(monkeypatch):
    from itertools import product

    procedure = runpy.run_path(str(BENCHMARK / "controls.py"))["compare_partitions"]
    heat, cool = (22.8, 23.), (24., 24.5, 24.75, 25., 25.5)
    table = {}
    for h in product(heat, repeat=7):
        for a, b in product(cool, repeat=2):
            # Reward both independent groups. A warmer setting in room 1 is compulsory.
            h_score = sum(x != target for x, target in zip(h, (23., *([22.8] * 6))))
            c_score = int(a != 24.5) + int(b != 24.)
            loss = h_score + 10 * c_score
            reading = dict(id=str(len(table)), electricity_kwh=100, primary=loss, sensitivity=0,
                           independent=loss, common=loss, by_room=[(loss, 0)] + [(0, 0)] * 6)
            table[h, (a, a, a, a, b, a, b)] = reading, dict(feasible=h[0] == 23.)
    monkeypatch.setitem(procedure.__globals__, "observe", lambda pair: pair[0])
    report = procedure(table)
    rows = report["matched"]
    assert [r["total"] for r in rows] == [10, 640, 50, 3200]
    assert [r["feasible"] for r in rows] == [5, 320, 25, 1600]
    assert [r["selected"]["primary"] for r in rows] == [16, 10, 6, 0]
    assert report["comfort_under_cap"]["primary"] == rows[-1]["selected"]
    table.popitem()
    with pytest.raises(ValueError, match="partition"):
        procedure(table)


def test_minimum_energy_to_preserve_primary_room_totals_retains_the_requested_secondary_limit():
    evaluate = runpy.run_path(str(BENCHMARK / "controls.py"))["price_of_protection"]

    def row(uid, energy, a, b, sensitivity):
        return dict(id=uid, electricity_kwh=energy, primary=a + b, sensitivity=sensitivity,
                    by_room=[(a, sensitivity), (b, 0)])

    reference = row("R", 100, 10, 10, 6)
    # Total primary discomfort falls, but one room loses a comfortable hour.
    target = row("T", 99, 11, 3, 7)
    rows = [reference, target, row("A", 101, 10, 4, 8), row("B", 103, 9, 5, 7)]
    results = evaluate(rows, reference, target)
    assert results["primary"]["eligible"] == 2 and results["primary"]["change_kwh"] == 1
    assert results["both_totals"]["selected"]["id"] == "B" and results["both_totals"]["change_kwh"] == 3
    empty = evaluate(rows[:-1], reference, target)["both_totals"]
    assert empty["eligible"] == 0 and empty["selected"] is empty["change_kwh"] is None


def test_matching_across_studies_requires_identical_results_and_resolved_inputs(tmp_path):
    compare = runpy.run_path(str(BENCHMARK / "controls.py"))["compare"]
    record = dict(metrics={"load": 12.0}, failures=[], feasible=True, score=1.)
    left, right = tmp_path / "a", tmp_path / "b"
    for path in (left, right):
        (path / "base").mkdir(parents=True)
        for name in ("plan.json", "zones.csv"):
            (path / name).write_text("record")
        (path / "source.json").write_text('{"heat_c": 23.0, "cool_c": 24.5}')
        controls = "HVACTemplate:Thermostat,Control,,23.0,,24.5;\n"
        equipment = "".join(f"HVACTemplate:Zone:PTHP,Z{i:03d},Control,0.133;\n" for i in range(1, 8))
        (path / "base/in.idf").write_text(controls + equipment)
    key = ((23.,) * 7, (24.5,) * 7)
    first, second = {key: (left, record)}, {key: (right, deepcopy(record))}
    assert compare(first, second, 1) == dict(matched=1, identical_idf=1, thermostat_aliases=0)
    with pytest.raises(ValueError, match="physical assignments"):
        compare(first, second, 2)
    second[key][1]["metrics"]["load"] += 1
    with pytest.raises(ValueError, match="metrics"):
        compare(first, second, 1)
    second[key][1]["metrics"]["load"] = 12.
    # Different shared setting plus explicit overrides on all rooms gives the same commands.
    (right / "source.json").write_text('{"heat_c": 23.0, "cool_c": 24.0}')
    local = controls.replace("24.5", "24.0") + "".join(
        controls.replace("Control", f"Z{i:03d}Control") for i in range(1, 8))
    local += "".join(f"HVACTemplate:Zone:PTHP,Z{i:03d},Z{i:03d}Control,0.133;\n" for i in range(1, 8))
    (right / "base/in.idf").write_text(local)
    assert compare(first, second, 1) == dict(matched=1, identical_idf=0, thermostat_aliases=1)
    (right / "base/in.idf").write_text(local.replace("0.133", "0.132"))
    with pytest.raises(ValueError, match="resolved simulation inputs"):
        compare(first, second, 1)
    (right / "base/in.idf").write_text(local.replace("Z001,Z001Control", "Z001,Control"))
    with pytest.raises(ValueError, match="misbound"):
        compare(first, second, 1)


def test_evidence_uses_each_declared_control_once():
    targets = runpy.run_path(str(BENCHMARK / "check.py"))["setpoints"]
    source = dict(
        configuration=dict(options=dict(cooling=dict(high=25.5, base=24.5), heating=dict(base=23.0)),
                           cooling_groups={"small": ["Z001"], "other": ["Z002"]}),
        zone_ids=dict(Z001="101", Z002="102"), heat_c=23., cool_c=24.5,
        cooling_c_by_zone=dict(Z001=25.5, Z002=24.5),
        choices={"cooling.small": "high", "cooling.other": "base", "heating": "base"},
    )
    zones = [dict(room_id="101", zone="Z001", heat_c=23, cool_c=25.5),
             dict(room_id="102", zone="Z002", heat_c=23, cool_c=24.5)]
    values = targets(source, zones)
    assert len(values) == 4
    assert values["Z001", "Zone Thermostat Cooling Setpoint Temperature"] == 25.5
    with pytest.raises(ValueError, match="Z001 cooling"):
        targets(source, [dict(zones[0], cool_c=24.5), zones[1]])
    changed = deepcopy(source)
    changed["configuration"]["cooling_groups"]["other"].append("Z001")
    with pytest.raises(ValueError, match="group rooms"):
        targets(changed, zones)
    with pytest.raises(ValueError, match="group temperatures"):
        targets(dict(source, cooling_c_by_zone={"Z001": 25.5}), zones)


def test_native_thermostat_requires_each_hour_and_rejects_one_mismatched_value():
    check = runpy.run_path(str(BENCHMARK / "check.py"))["thermostat_series"]
    db = sqlite3.connect(":memory:")
    try:
        db.executescript("""
            CREATE TABLE ReportDataDictionary(ReportDataDictionaryIndex, KeyValue, Name, Units, ReportingFrequency);
            CREATE TABLE ReportData(ReportDataDictionaryIndex, TimeIndex, Value);
            CREATE TABLE Time(TimeIndex, Interval, WarmupFlag, EnvironmentPeriodIndex);
            CREATE TABLE EnvironmentPeriods(EnvironmentPeriodIndex, EnvironmentType);
            INSERT INTO EnvironmentPeriods VALUES(1,3);
            INSERT INTO ReportDataDictionary VALUES(1,'Z001','Zone Thermostat Cooling Setpoint Temperature','C','Hourly');
        """)
        db.executemany("INSERT INTO Time VALUES(?,60,0,1)", ((h,) for h in range(8760)))
        db.execute("INSERT INTO ReportData SELECT 1,TimeIndex,24.5 FROM Time")
        expected = {("Z001", "Zone Thermostat Cooling Setpoint Temperature"): 24.5}
        check(db, expected)
        db.execute("UPDATE ReportData SET Value=25.5 WHERE TimeIndex=4")
        with pytest.raises(ValueError, match="maximum"):
            check(db, expected)
        db.execute("UPDATE ReportData SET Value=24.5,TimeIndex=5 WHERE TimeIndex=4")
        with pytest.raises(ValueError, match="Incomplete"):
            check(db, expected)
    finally:
        db.close()
