"""Read-only, independent SQL calendar tests, including swaps with constant row count."""

from contextlib import closing
from pathlib import Path
import sqlite3

import numpy as np
import pytest


@pytest.fixture
def db():
    with closing(sqlite3.connect(":memory:")) as database:
        database.executescript("""
        CREATE TABLE Time(TimeIndex INTEGER, Hour INTEGER,IntervalType INTEGER, Interval INTEGER, WarmupFlag INTEGER);
        CREATE TABLE ReportDataDictionary(ReportDataDictionaryIndex INTEGER,KeyValue TEXT,Name TEXT,ReportingFrequency TEXT);
        CREATE TABLE ReportData(ReportDataDictionaryIndex INTEGER,TimeIndex INTEGER, Value REAL);
        INSERT INTO ReportDataDictionary VALUES(5,'A','Heat','Hourly'), (12,NULL,'Fans','Hourly'),(17,'A','Heat','HVAC System Timestep');
        INSERT INTO ReportData VALUES(17,2,42);
        """)
        database.executemany(
            "INSERT INTO Time VALUES(?,?,1,60,0)",
            [(i * 3, i % 24 + 1) for i in range(8760)],
        )
        database.executemany(
            "INSERT INTO ReportData VALUES(?,?,?)",
            [(key, i * 3, i + key) for i in reversed(range(8760)) for key in (12, 5)],
        )
        yield database


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac")
    )
    from check_hourly import collect

    return collect


def test_one_pass_preserves_row_identity_without_writes(db, reader):
    db.execute("PRAGMA query_only=ON")
    queries = []
    db.set_trace_callback(queries.append)
    hourly = reader(db)
    assert np.array_equal(hourly(None, "Fans"), np.arange(8760) + 12)
    assert np.array_equal(hourly("A", "Heat"), np.arange(8760) + 5)
    assert len([q for q in queries if " FROM ReportData " in q]) == 1
    with pytest.raises(ValueError, match="Missing hourly"):
        hourly("B", "Heat")


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM ReportData WHERE ReportDataDictionaryIndex=5 AND TimeIndex=0",
        "UPDATE ReportData SET TimeIndex=3 WHERE ReportDataDictionaryIndex=5 AND TimeIndex=0",
        "UPDATE ReportData SET ReportDataDictionaryIndex=12 WHERE ReportDataDictionaryIndex=5 AND TimeIndex=0",
        "UPDATE ReportData SET Value=NULL WHERE TimeIndex=9",
        "UPDATE Time SET Hour=4 WHERE TimeIndex=0",
        "UPDATE Time SET WarmupFlag=1 WHERE TimeIndex=6",
        "INSERT INTO ReportDataDictionary VALUES(4,'A','Heat','Hourly')",
    ],
)
def test_incomplete_misaligned_or_duplicate_hour(db, reader, sql):
    db.execute(sql)
    with pytest.raises(ValueError):
        reader(db)
