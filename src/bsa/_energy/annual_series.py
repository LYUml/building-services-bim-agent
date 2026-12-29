"""One read-only EnergyPlus weather run, shared by independent annual audits."""

import math
import sqlite3
from array import array
from contextlib import closing
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from .engine import ProjectError
from .source_refs import file_hash


def calendar_hours(year):
    current = date(year, 1, 1)
    while current.year == year:
        for hour in range(1, 25):
            yield current.month, current.day, hour
        current += timedelta(days=1)


@dataclass(frozen=True)
class Snapshot:
    completed: list
    environments: list
    calendar: dict
    columns: dict

    def rows(self, names, *, indexed=False):
        """Expose the original SQL fields in the same order to each consumer."""
        for label in sorted(self.columns, key=lambda k: (k[0], k[1] or "")):
            if label[0] not in names:
                continue
            times, values = self.columns[label]
            for time_id, value in zip(times, values):
                stamp = self.calendar[time_id]
                if indexed:
                    yield (*label, time_id, *stamp, value)
                else:
                    yield (*label, *stamp, value)


def _read(db):
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("BEGIN")
    completed = db.execute("SELECT Completed,CompletedSuccessfully FROM Simulations").fetchall()
    if len(completed) != 1:
        raise ProjectError("one SQL simulation record required")
    environments = db.execute(
        "SELECT EnvironmentPeriodIndex,EnvironmentName,EnvironmentType FROM EnvironmentPeriods"
    ).fetchall()
    if len(environments) != 1 or environments[0][2] != 3:
        raise ProjectError("one weather run environment and no sizing/design-day environments required")
    rows = db.execute(
        """SELECT TimeIndex,Year,Month,Day,Hour,Minute,Interval
                       FROM Time WHERE EnvironmentPeriodIndex=? AND COALESCE(WarmupFlag,0)=0""",
        (environments[0][0],),
    )
    stamps = {row[0]: row[1:] for row in rows}
    columns = {}
    lookup = {}
    for i, *fields in db.execute("""SELECT ReportDataDictionaryIndex,Name,KeyValue,Units,ReportingFrequency
                                  FROM ReportDataDictionary"""):
        label = tuple(fields)
        lookup[i] = columns.setdefault(label, (array("q"), array("d")))
    for i, t, v in db.execute("""SELECT ReportDataDictionaryIndex,TimeIndex,Value
                              FROM ReportData ORDER BY TimeIndex"""):
        if t not in stamps:
            continue
        if i not in lookup or v is None:
            raise ProjectError("Invalid native report data reference or missing value")
        times, values = lookup[i]
        times.append(t)
        values.append(v)
    return Snapshot(completed, environments, stamps, columns)


def read(source):
    """No process cache. A path always triggers a fresh, source-bound snapshot."""
    if isinstance(source, Snapshot):
        return source
    path = Path(source).resolve()
    digest = file_hash(path)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        report = _read(db)
    if file_hash(path) != digest:
        raise ProjectError("Native annual results changed while reading")
    return report


def hourly(snapshot, year, name, unit, expected_keys):
    """Collect full native hourly series for each expected key once."""
    series = {key: [] for key in expected_keys}
    calendar = list(calendar_hours(year))
    for _, key, units, freq, y, m, d, h, minute, interval, value in snapshot.rows({name}):
        if (
            key not in series
            or units != unit
            or freq != "Hourly"
            or y != year
            or minute != 0
            or interval != 60
            or not math.isfinite(value)
            or (unit != "C" and value < 0)
        ):
            raise ValueError("Unexpected key, unit or timestamp for " + name)
        values = series[key]
        if len(values) >= len(calendar) or (m, d, h) != calendar[len(values)]:
            raise ValueError("Duplicate or out-of-order hourly value for " + name)
        values.append(value)
    if not series or any(len(values) != len(calendar) for values in series.values()):
        raise ValueError("Incomplete reporting year for " + name)
    return series
