"""Exercise the native SQL projection without an EnergyPlus installation."""

import sqlite3
from contextlib import closing

import pytest
from bsa.annual_evaluator import metrics

from bsa import annual_series, work_area


@pytest.fixture
def database():
    with work_area.scratch() as root:
        path = root / "model #1.sql"
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
            CREATE TABLE Simulations (Completed,CompletedSuccessfully);
            INSERT INTO Simulations VALUES ('FALSE','FALSE');
            CREATE TABLE EnvironmentPeriods (EnvironmentPeriodIndex,EnvironmentName,EnvironmentType);
            INSERT INTO EnvironmentPeriods VALUES (1, 'ANNUAL', 3);
            CREATE TABLE Time (TimeIndex,EnvironmentPeriodIndex,Year,Month,Day,Hour,Minute,Interval,WarmupFlag);
            INSERT INTO Time VALUES (1,1,2025,1,1,1,0,60,1),(2,1,2025,1,1,1,0,60,0),(3,1,2025,1,1,2,0,60,NULL);
            CREATE TABLE ReportDataDictionary (ReportDataDictionaryIndex,Name,KeyValue,Units,ReportingFrequency);
            INSERT INTO ReportDataDictionary VALUES (1,'Zone temperature','B','C','Hourly'),(2,'Meter',NULL,'J','Hourly');
            CREATE TABLE ReportData (ReportDataDictionaryIndex,TimeIndex,Value);
            INSERT INTO ReportData VALUES (1,3,24),(1,2,22),(1,1,19),(2,2,3600),(2,3,7200);
            """)
        yield path


def test_one_consistent_snapshot_new_reads_never_use_a_stale_cache(database):
    snap = annual_series.read(database)
    assert list(snap.rows({"Meter"})) == [
        ("Meter", None, "J", "Hourly", 2025, 1, 1, 1, 0, 60, 3600),
        ("Meter", None, "J", "Hourly", 2025, 1, 1, 2, 0, 60, 7200),
    ]
    assert snap.completed == [("FALSE", "FALSE")]
    assert annual_series.read(snap) is snap
    first = list(snap.rows({"Zone temperature"}, indexed=True))
    assert [r[4] for r in first] == [2, 3]
    with closing(sqlite3.connect(database)) as db:
        db.executescript("UPDATE ReportData SET Value=25 WHERE TimeIndex=3")
    assert list(snap.rows({"Zone temperature"}, indexed=True)) == first
    assert annual_series.read(database) != snap


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO Simulations VALUES(1,1)",
        "INSERT INTO EnvironmentPeriods VALUES(2,'DESIGN DAY',1)",
        "UPDATE ReportData SET Value=NULL WHERE TimeIndex=2",
        "UPDATE ReportData SET ReportDataDictionaryIndex=3 WHERE TimeIndex=2",
    ],
)
def test_invalid_report_structure(database, sql):
    with closing(sqlite3.connect(database)) as db:
        db.executescript(sql)
    with pytest.raises(ValueError):
        annual_series.read(database)


def test_short_year_or_bad_units_cannot_pass(database):
    snap = annual_series.read(database)
    with pytest.raises(ValueError, match="year"):
        annual_series.hourly(snap, 2025, "Zone temperature", "C", ["B"])
    with pytest.raises(ValueError, match="Unexpected"):
        annual_series.hourly(snap, 2025, "Meter", "W", [None])


def test_accounting_checks_coincidence_and_never_adds_thermal_load_to_the_meter():
    data = dict(
        facility_w=[1100, 900],
        lighting_w=[100, 300],
        ptac_w=[900, 500],
        equipment_w=[50, 50],
        ventilation_fan_w=[50, 50],
        cooling_thermal_w=[2400, 1600],
    )
    solver = dict(rate_tolerance_w=1e-6, energy_tolerance_kwh=1e-6)
    totals, gap = metrics._energy(data, solver)
    assert gap == 0 and totals["electricity_kwh"] == 2 and totals["peak_electric_kw"] == 1.1
    assert totals["cooling_thermal_kwh"] == 4
    with pytest.raises(ValueError, match="meter"):
        metrics._energy(dict(data, facility_w=[1000, 1000]), solver)
