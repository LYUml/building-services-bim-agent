"""Resolve all hourly outputs in one read-only pass over an EnergyPlus year."""

import numpy as np

from check_program import require


def collect(db):
    stamps = db.execute(
        "SELECT TimeIndex,Hour FROM Time WHERE IntervalType=1 AND Interval=60 "
        "AND COALESCE(WarmupFlag,0)=0 ORDER BY TimeIndex"
    ).fetchall()
    require(
        len(stamps) == 8760 and all(h == i % 24 + 1 for i, (_, h) in enumerate(stamps)),
        "Hourly calendar",
    )
    times = np.array([v[0] for v in stamps], dtype="i8")
    definitions = db.execute(
        "SELECT ReportDataDictionaryIndex,KeyValue,Name FROM ReportDataDictionary "
        "WHERE ReportingFrequency='Hourly' ORDER BY ReportDataDictionaryIndex"
    ).fetchall()
    labels = [(k, name) for _, k, name in definitions]
    require(
        labels and len(set(labels)) == len(labels), "Duplicate or missing hourly output"
    )
    # Some engine builds provide no ReportData index. Subquery membership keeps
    # the HVAC step rows out of memory without reopening the table per signal.
    rows = np.fromiter(
        db.execute(
            "SELECT ReportDataDictionaryIndex,TimeIndex,Value FROM ReportData WHERE "
            "ReportDataDictionaryIndex IN (SELECT ReportDataDictionaryIndex FROM "
            "ReportDataDictionary WHERE ReportingFrequency='Hourly')"
        ),
        dtype=[("column", "i8"), ("time", "i8"), ("value", "f8")],
    )
    require(
        len(rows) == len(times) * len(labels) and np.isfinite(rows["value"]).all(),
        "Incomplete hourly outputs",
    )
    order = np.lexsort((rows["time"], rows["column"]))
    values = rows[order].reshape(len(labels), len(times))
    for ids, (column, _, _) in zip(values, definitions, strict=True):
        require(
            (ids["column"] == column).all() and np.array_equal(ids["time"], times),
            "Incomplete or duplicate hourly series",
        )
    table = dict(zip(labels, values["value"], strict=True))

    def read(key, name):
        require((key, name) in table, "Missing hourly series " + str(key) + " " + name)
        return table[key, name]

    return read
