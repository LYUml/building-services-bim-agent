"""EnergyPlus meter identities and validated calendar and SQL series."""

from collections import defaultdict
from datetime import date, timedelta

import numpy as np

from . import coil_steps

METERS = [
    "Electricity:Facility",
    "Heating:Electricity",
    "Cooling:Electricity",
    "Fans:Electricity",
    "InteriorLights:Electricity",
    "InteriorEquipment:Electricity",
]


def calendar(con):
    dates = [
        (2025, dt.month, dt.day, h)
        for n in range(365)
        for dt in [date(2025, 1, 1) + timedelta(days=n)]
        for h in range(1, 25)
    ]
    hits = con.execute(
        "SELECT TimeIndex,Year,Month,Day,Hour FROM Time WHERE IntervalType=1 AND Interval=60 AND COALESCE(WarmupFlag,0)=0 ORDER BY TimeIndex"
    ).fetchall()
    if [q[1:] for q in hits] != dates:
        raise ValueError("Incomplete hourly calendar")
    return np.array(hits).T


def series(con):
    columns = {}
    data = defaultdict(list)
    for index, key, name, freq, units in con.execute(
        "SELECT ReportDataDictionaryIndex,KeyValue,Name,ReportingFrequency,Units FROM ReportDataDictionary"
    ):
        tag = (key, name, freq, units)
        if tag in columns:
            raise ValueError("Duplicate meter")
        columns[tag] = index
    skip_steps = (
        " WHERE ReportDataDictionaryIndex NOT IN (SELECT ReportDataDictionaryIndex "
        "FROM ReportDataDictionary WHERE ReportingFrequency='HVAC System Timestep')"
        if any(key[2] == coil_steps.DETAIL for key in columns)
        else ""
    )
    for i, t, v in con.execute(
        "SELECT ReportDataDictionaryIndex,TimeIndex,Value FROM ReportData"
        + skip_steps
        + " ORDER BY TimeIndex"
    ):
        data[i].append((t, v))
    ids, _, month, _, hours = calendar(con)
    period = {
        name: np.array(
            [
                p[0]
                for p in con.execute(
                    "SELECT TimeIndex FROM Time WHERE IntervalType=? ORDER BY TimeIndex",
                    (kind,),
                )
            ]
        )
        for name, kind in [("Monthly", 3), ("Run Period", 4)]
    }
    if len(period["Monthly"]) != 12 or len(period["Run Period"]) != 1:
        raise ValueError("Incomplete annual run")
    period["Hourly"] = ids

    def values(key, name, units="J", freq="Hourly"):
        col = columns[key, name, freq, units]
        t, v = np.asarray(data[col], dtype=float).T
        if not np.array_equal(t, period[freq]) or not np.isfinite(v).all():
            raise ValueError("Incomplete or invalid " + name)
        return v

    return month, hours, values
