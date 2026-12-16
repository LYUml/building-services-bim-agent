"""Separate reversals from concurrent outputs and protect the whole reporting year."""

from contextlib import closing
import sqlite3

import numpy as np
import pytest

from bsa.roomair import coil_steps as steps


def profile(a, b):
    x, y = np.array(a, dtype=float), np.array(b, dtype=float)
    group = np.array([0, 0, 0, 1, 1])
    return steps.analyse(
        group, x, y, np.bincount(group, weights=x), np.bincount(group, weights=y)
    )


def test_hours_do_not_identify_overlap():
    reversal = profile([0, 0, 12, 13, 0], [10, 0, 0, 0, 14])
    assert reversal["same_step_h"] == reversal["same_step_count"] == 0
    assert reversal["separate_steps_h"] == 2
    assert [v["first"] for v in reversal["hours"]] == ["cool", "heat"]
    conflict = profile([12, 0, 0, 5, 8], [10, 0, 0, 9, 5])
    assert conflict["same_step_count"] == 3 and conflict["same_step_h"] == 2
    assert conflict["separate_steps_h"] == 0
    assert conflict["heating_overlap_kwh"] == pytest.approx(25 / 3.6e6)
    assert conflict["cooling_overlap_kwh"] == pytest.approx(24 / 3.6e6)
    assert steps.check({"Z": reversal}, {"Z": conflict}, "base") == [
        "base Z same-step heating and cooling"
    ]
    assert not steps.check({"Z": conflict}, {"Z": reversal}, "base")
    with pytest.raises(ValueError, match="Missing HVAC"):
        steps.check({"Z": reversal}, {}, "base")


@pytest.mark.parametrize("bad", [[1, 2], [1, 3, -1], [1, 2, float("nan")], [0, 2, 1]])
def test_hourly_energy_must_match_each_hour(bad):
    group = np.array([0, 0, 1])
    with pytest.raises(ValueError, match="hourly totals"):
        steps.analyse(
            group,
            np.array(bad),
            np.array([0, 0, 0]),
            np.array([3, 0]),
            np.array([0, 0]),
        )


def test_cannot_drop_a_step_or_hide_one_on_another_day():
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
        CREATE TABLE Time(TimeIndex INTEGER,Month INTEGER,Day INTEGER,Hour INTEGER,Minute INTEGER,Interval INTEGER,IntervalType INTEGER,WarmupFlag INTEGER);
        CREATE TABLE ReportDataDictionary(ReportDataDictionaryIndex INTEGER,KeyValue TEXT,Name TEXT,Units TEXT,ReportingFrequency TEXT);
        CREATE TABLE ReportData(TimeIndex INTEGER,ReportDataDictionaryIndex INTEGER,Value REAL);
        """)
        ids = np.arange(3, 3 * 8760 + 1, 3)
        points = []
        for h, end in enumerate(ids.tolist()):
            hour = h % 24
            points.extend(
                [
                    (end - 2, 1, 1, hour, 12, 12, -1, 0),
                    (end - 1, 1, 1, hour + 1, 0, 48, -1, 0),
                    (end, 1, 1, hour + 1, 0, 60, 1, None),
                ]
            )
        db.executemany("INSERT INTO Time VALUES(?,?,?,?,?,?,?,?)", points)
        clock, group = steps.clock(db, ids)
        assert len(group) == 17520
        assert group.tolist()[:4] == [0, 0, 1, 1]
        db.execute("UPDATE Time SET Hour=8 WHERE TimeIndex=1")
        with pytest.raises(ValueError, match="times"):
            steps.clock(db, ids)
        db.execute("DELETE FROM Time WHERE TimeIndex IN (1,2)")
        with pytest.raises(ValueError, match="coverage"):
            steps.clock(db, ids)
        db.execute(
            "INSERT INTO ReportDataDictionary VALUES(1,'A','H','J','HVAC System Timestep')"
        )
        db.executemany("INSERT INTO ReportData VALUES(?,1,0)", [(1,), (2,)])
        assert steps.values(db, "A", "H", clock[:2]).tolist() == [0, 0]
        db.execute("UPDATE ReportData SET TimeIndex=1")
        with pytest.raises(ValueError, match="Misaligned"):
            steps.values(db, "A", "H", clock[:2])
        db.execute(
            "INSERT INTO ReportDataDictionary VALUES(2,'A','H','J','HVAC System Timestep')"
        )
        with pytest.raises(ValueError, match="duplicate"):
            steps.values(db, "A", "H", clock[:2])


def test_report_must_show_both_models_and_every_attempt():
    duty = profile([1, 0, 1, 1, 0], [0, 1, 1, 0, 1])
    cases = {s: dict(coil_steps={"Z001": duty}) for s in ["base", "near_rating"]}
    study = dict(
        selected=0,
        attempts=[dict(cases=cases), dict(cases=cases), dict(reasons=["infeasible"])],
    )
    text = []
    steps.pages(
        study,
        lambda *a: text.extend(a),
        lambda y, x, t, *a: text.extend(t),
        lambda x, y, t, *a: text.append(t),
        None,
        None,
    )
    body = " ".join(" ".join(text).split())
    steps.verify(body, study)
    for part in ("2 R Z001", "1 P Z001", steps.NOTE):
        with pytest.raises(ValueError, match="comparison"):
            steps.verify(body.replace(part, "wrong"), study)
