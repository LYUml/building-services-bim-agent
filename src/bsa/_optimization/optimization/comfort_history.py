"""Reconcile the occupied-hour comfort states with native annual histories."""

from contextlib import closing
import sqlite3

from ..readback.codec import load_json
from ..source_refs import file_hash


FIELDS = (
    ("Zone Mean Air Temperature", "C"),
    ("Zone Mean Radiant Temperature", "C"),
    ("Zone Air Relative Humidity", "%"),
)


def _histories(db, rooms):
    """Read only the three fields needed by the same PMV calculation, keyed by hour."""
    import numpy as np
    from bsa.roomair.annual import calendar

    ids, _, month, _, hours = calendar(db)
    expected = {(zone, name, unit) for zone in rooms for name, unit in FIELDS}
    keys = {}
    query = ("SELECT ReportDataDictionaryIndex, KeyValue, Name, Units FROM ReportDataDictionary "
             "WHERE ReportingFrequency = 'Hourly'")
    for index, zone, field, unit in db.execute(query):
        column = (zone, field, unit)
        if column in expected:
            if index in keys or column in keys.values():
                raise ValueError("Duplicate hourly comfort input")
            keys[index] = column
    if set(keys.values()) != expected:
        raise ValueError("Missing hourly comfort input")
    order = sorted(keys)
    count = len(ids) * len(order)
    query = ("SELECT ReportDataDictionaryIndex, TimeIndex, Value FROM ReportData "
             f"WHERE ReportDataDictionaryIndex IN ({','.join('?' for _ in order)}) "
             "ORDER BY ReportDataDictionaryIndex, TimeIndex LIMIT ?")
    series = np.fromiter(db.execute(query, (*order, count + 1)), dtype=[("key", "i8"), ("id", "i8"), ("v", "f8")])
    if len(series) != count:
        raise ValueError("Incomplete hourly comfort series")
    series = series.reshape(len(order), len(ids))
    if (not np.all(series["key"] == np.asarray(order)[:, None]) or not np.all(series["id"] == ids)
            or not np.isfinite(series["v"]).all()):
        raise ValueError("Misaligned or nonfinite hourly comfort series")
    return month, hours, {keys[index]: series["v"][i] for i, index in enumerate(order)}


def states(folder, basis):
    """Reconstruct both states on the same awake hours. Do not re-run EnergyPlus."""
    if (folder / "native.zip").exists():
        from bsa.roomair.optimization.replay import ARTIFACTS

        with ARTIFACTS.view(folder) as saved:
            return _states(saved, basis)
    return _states(folder, basis)


def _states(folder, basis):
    import numpy as np
    from bsa.roomair.annual import comfort

    annual = load_json(folder / "annual.json")["base"]
    sql = folder / "base/eplusout.sql"
    if file_hash(sql) != annual["sql_sha256"]:
        raise ValueError("Hourly comfort requires the original EnergyPlus SQL file")
    with closing(sqlite3.connect(sql.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA temp_store=MEMORY")
        month, hour, data = _histories(db, basis["rooms"])
    sim = basis["simulation"]
    awake = np.isin(hour, sim["awake_hours"])
    if int(awake.sum()) != basis["awake_h"]:
        raise ValueError("Different hourly comfort period")
    for zone in sorted(basis["rooms"]):
        values = [data[zone, field, unit] for field, unit in FIELDS]
        traces = {}
        for name, speed in (("comfort", "vr_ms"), ("sensitivity", "sensitivity_ms")):
            measured = comfort(*values, month, awake, sim, sim[speed], trace=(traces, name))
            reference = annual["zones"][zone][name]
            for key in ("hours", "inside_hours", "unavailable_hours", "fraction", "vr_ms", "status"):
                if measured[key] != reference[key]:
                    raise ValueError(f"Hourly comfort disagrees with {zone} {name} {key}")
        yield zone, traces["comfort"], traces["sensitivity"]
