"""Adverse speed assignments and matching against the original hourly calendar."""

from contextlib import closing
from datetime import date, timedelta
from itertools import product
import sqlite3

import pytest

from bsa.optimization import comfort_history, hourly_speed


def test_allowances_match_every_adverse_subset_and_include_missing_values():
    for primary in ("PPPP", "PCW?", "WCCP", "PP?P"):
        for alternate in ("PCPW", "P?C?", "PPPP", "WWCW"):
            assignments = list(product((0, 1), repeat=4))
            counts = {bits: sum((primary, alternate)[b][i] != "P" for i, b in enumerate(bits))
                      for bits in assignments}
            for allowed in range(4):
                expected = [max(v for bits, v in counts.items() if sum(bits) <= budget) for budget in range(5)]
                result = hourly_speed.summarize(primary, alternate, allowed)
                assert result["worst_deficit_h"] == expected[-1]
                assert result["comfort_fraction"] == (4 - expected[-1]) / 4
                assert result["both_fail_h"] == sum(a != "P" and b != "P" for a, b in zip(primary, alternate))
                assert result["allowance_h"] == max((i for i in range(5) if expected[i] <= allowed),
                                                   default=allowed - expected[0])
    for invalid in ["", "PPC", "PCXF"]:
        with pytest.raises(ValueError):
            hourly_speed.summarize("PPPP", invalid, 2)


def test_integer_pass_threshold_includes_equality():
    assert hourly_speed.thresholds(3285, 0.8) == 657
    assert hourly_speed.thresholds(3285, 0.8000000000000002) == 656
    assert hourly_speed.thresholds(365, 1) == 0
    for fraction in (-1, 0, False, 1.01):
        with pytest.raises(ValueError):
            hourly_speed.thresholds(365, fraction)


def test_benchmark_rechecks_the_whole_budget_envelope(monkeypatch):
    import runpy
    import sys
    from bsa import workspace

    np = pytest.importorskip("numpy")
    monkeypatch.syspath_prepend(str(workspace.ROOT))
    # A different benchmark may already own the top-level controls module.
    monkeypatch.setitem(sys.modules, "controls", None)
    audit = runpy.run_module("benchmarks.optimization.speed_audit")
    values = np.broadcast_to([23., 24., 50.], (3285, 7, 3))
    losses = audit["deficits"](values)
    assert losses.shape == (2, 3285, 7) and losses.dtype == bool
    for a, b, overlap in [(372, 466, 159), (300, 357, 0), (658, 100, 100), (657, 657, 657)]:
        pair = np.zeros((2, 3285), dtype=bool)
        pair[0, :a] = True
        pair[1, a-overlap:a-overlap+b] = True
        primary, alternate = ("".join("W" if x else "P" for x in row) for row in pair)
        assert audit["profile"](pair) == hourly_speed.summarize(primary, alternate, 657)


def test_hourly_states_tie_both_tests_to_the_same_calendar_and_sql(tmp_path):
    np = pytest.importorskip("numpy")
    from bsa.roomair.annual import comfort
    from bsa.source_refs import file_hash
    from bsa.readback.codec import dump_json

    (tmp_path / "base").mkdir()
    sql = tmp_path / "base/eplusout.sql"
    dates = [date(2025, 1, 1) + timedelta(days=i // 24) for i in range(8760)]
    columns = [(2, "Zone Air Relative Humidity", "%", 50.),
               (4, "Zone Mean Air Temperature", "C", 23.),
               (9, "Zone Mean Radiant Temperature", "C", 24.)]
    with closing(sqlite3.connect(sql)) as db:
        db.executescript("""
            CREATE TABLE Time (TimeIndex, Year, Month, Day, Hour, IntervalType, Interval, WarmupFlag);
            CREATE TABLE ReportDataDictionary (ReportDataDictionaryIndex, KeyValue, Name, Units, ReportingFrequency);
            CREATE TABLE ReportData (ReportDataDictionaryIndex, TimeIndex, Value);
        """)
        db.executemany("INSERT INTO Time VALUES (?, 2025, ?, ?, ?, 1, 60, 0)",
                       ((i + 1, d.month, d.day, i % 24 + 1) for i, d in enumerate(dates)))
        for key, label, unit, value in columns:
            db.execute("INSERT INTO ReportDataDictionary VALUES (?, 'Z001', ?, ?, 'Hourly')", (key, label, unit))
            db.executemany("INSERT INTO ReportData VALUES (?, ?, ?)", ((key, i, value) for i in range(8760, 0, -1)))
        db.commit()
    settings = dict(awake_hours=[7, 18], met=1.1, summer_clo=0.6, winter_clo=1., vr_ms=0.1, sensitivity_ms=0.2,
                    pmv_limit=0.5, ppd_limit=10, comfort_fraction=0.8)
    basis = dict(rooms={"Z001": "room"}, simulation=settings, awake_h=730)
    month = np.array([d.month for d in dates])
    awake = np.isin(1 + np.arange(8760) % 24, settings["awake_hours"])
    trace, detail = {}, {}
    for name, speed in (("comfort", 0.1), ("sensitivity", 0.2)):
        detail[name] = comfort(*[np.full(8760, v) for v in (23., 24., 50.)], month, awake, settings, speed,
                               trace=(trace, name))
    digest = file_hash(sql)
    report = dict(sql_sha256=digest, zones=dict(Z001=detail))
    dump_json(tmp_path / "annual.json", dict(base=report))
    assert list(comfort_history.states(tmp_path, basis)) == [("Z001", trace["comfort"], trace["sensitivity"])]
    assert file_hash(sql) == digest
    with closing(sqlite3.connect(sql)) as db:
        db.execute("UPDATE ReportData SET TimeIndex=3 WHERE TimeIndex=2")
        db.commit()
        with pytest.raises(ValueError, match="Misaligned"):
            comfort_history._histories(db, basis["rooms"])
    with pytest.raises(ValueError, match="original EnergyPlus SQL"):
        list(comfort_history.states(tmp_path, basis))
