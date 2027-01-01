"""Audit the AC026 example's hourly decisions directly against the original SQL columns."""

import argparse
from contextlib import closing
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

import numpy as np

from bsa.roomair.comfort import pmv_ppd

if __package__:
    from .controls import require
else:
    from controls import require


ZONES = [f"Z00{i}" for i in range(1, 8)]
AWAKE = [7, 8, 9, 17, 18, 19, 20, 21, 22]
SIZES = {"cooling-check": 10, "seasonal-zones": 3200, "half-degree": 2048, "targeted": 432, "room-cooling": 256}
FIELDS = [("Zone Mean Air Temperature", "C"), ("Zone Mean Radiant Temperature", "C"),
          ("Zone Air Relative Humidity", "%")]
CALENDAR = [(date(2025, 1, 1) + timedelta(days=i // 24), i % 24 + 1) for i in range(8760)]
MONTHS = np.array([d.month for d, hour in CALENDAR if hour in AWAKE])


def observations(connection):
    """Read by physical field and zone. Reorder by the full calendar, checking time IDs."""
    times = connection.execute(
        "SELECT TimeIndex,Year,Month,Day,Hour FROM Time "
        "WHERE COALESCE(WarmupFlag,0)=0 AND IntervalType=1 AND Interval=60 ORDER BY Month,Day,Hour"
    ).fetchall()
    require([(date(y, m, d), h) for _, y, m, d, h in times] == CALENDAR, "Unexpected hourly calendar")
    ids = np.array([t[0] for t in times])
    require(len(set(ids)) == 8760, "Repeated hour")
    active = np.isin([h for _, h in CALENDAR], AWAKE)
    fields = [(zone, *name) for zone in ZONES for name in FIELDS]
    dictionary = {}
    for i, zone, name, unit in connection.execute(
            "SELECT ReportDataDictionaryIndex,KeyValue,Name,Units FROM ReportDataDictionary "
            "WHERE ReportingFrequency='Hourly'"):
        key = zone, name, unit
        if key in fields:
            require(key not in dictionary, "Repeated variable")
            dictionary[key] = i
    require(set(dictionary) == set(fields), "Missing variable or different units")
    codes = np.array([dictionary[k] for k in fields])
    require(len(set(codes)) == 21, "Repeated column ID")
    placeholders = ",".join("?" for _ in fields)
    sql = ("SELECT TimeIndex,ReportDataDictionaryIndex,Value FROM ReportData "
           f"WHERE ReportDataDictionaryIndex IN ({placeholders}) LIMIT ?")
    expected = len(fields) * 8760
    values = np.fromiter(connection.execute(sql, (*codes.tolist(), expected + 1)),
                         dtype=[("t", "i8"), ("d", "i8"), ("v", "f8")])
    require(len(values) == expected and np.isfinite(values["v"]).all(), "Incomplete temperature or humidity history")
    ordered = values[np.lexsort((values["d"], values["t"]))].reshape((8760, len(fields)))
    # Convert the two sorted axes back to calendar order and zone/field order.
    ordered = ordered[np.argsort(np.argsort(ids))][:, np.argsort(np.argsort(codes))]
    require((ordered["t"] == ids[:, None]).all() and (ordered["d"] == codes).all(), "Hourly alignment")
    return ordered["v"][active].reshape((3285, 7, 3))


def deficits(values):
    """Reuse only the PMV/PPD kernel. Check all rooms together, separately by clothing period."""
    shape = (2, 3285, 7)
    loss = np.ones(shape, dtype=bool)
    for i, speed in enumerate((0.1, 0.2)):
        for mask, clo in [((MONTHS >= 5) & (MONTHS <= 9), 0.6), ((MONTHS < 5) | (MONTHS > 9), 1.0)]:
            air, radiant, rh = np.moveaxis(values[mask], 2, 0)
            vote, ppd = pmv_ppd(air, radiant, speed, rh, 1.1, clo)
            loss[i, mask] = ~((np.abs(vote) <= 0.5) & (ppd <= 10))
    return loss


def profile(pair):
    """Try every integer budget by accumulating the sorted incremental losses."""
    first, second = pair
    primary, secondary = map(int, pair.sum(axis=1))
    increments = np.maximum(0, second.astype(int) - first.astype(int))
    envelope = primary + np.cumsum(np.r_[0, np.sort(increments)[::-1]])
    allowable = np.flatnonzero(envelope <= 657)
    worst = int(envelope[-1])
    require(worst == int((first | second).sum()), "Switching envelope")
    return dict(primary_deficit_h=primary, sensitivity_deficit_h=secondary, both_fail_h=int((first & second).sum()),
                additional_at_sensitivity_h=int(increments.sum()), worst_deficit_h=worst,
                comfort_fraction=(3285 - worst) / 3285, allowance_h=int(allowable[-1]) if len(allowable) else 657 - primary)


def check_trial(directory, row):
    simulation = json.loads((directory / "source.json").read_bytes())["configuration"]["brief"]["simulation"]
    required = dict(awake_hours=AWAKE, vr_ms=0.1, sensitivity_ms=0.2, summer_clo=0.6, winter_clo=1,
                    met=1.1, pmv_limit=0.5, ppd_limit=10, comfort_fraction=0.8)
    require(all(simulation[k] == v for k, v in required.items()), "Different study settings")
    raw = json.loads((directory / "annual.json").read_bytes())["base"]
    if (directory / "native.zip").exists():
        from bsa.roomair.optimization.replay import ARTIFACTS

        with ARTIFACTS.view(directory) as restored:
            return check_trial(restored, row)
    sql = (directory / "base/eplusout.sql").resolve()
    require(sha256(sql.read_bytes()).hexdigest() == raw["sql_sha256"], "Native SQL digest")
    with closing(sqlite3.connect(sql.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        loss = deficits(observations(db))
    for i, k in enumerate(("comfort", "sensitivity")):
        for j, z in enumerate(ZONES):
            annual = raw["zones"][z][k]
            require(annual["hours"] == 3285 and annual["inside_hours"] == 3285 - loss[i, :, j].sum(),
                    f"Room {z} {k} hours")
    require(loss[0].sum() == row["metrics"]["awake_discomfort_h"], "Primary discomfort total")
    rooms = {z: profile(loss[:, :, j]) for j, z in enumerate(ZONES)}
    metrics = dict(min_hourly_speed_comfort_fraction=min(v["comfort_fraction"] for v in rooms.values()),
                   worst_hourly_speed_discomfort_h=int(np.any(loss, axis=0).sum()),
                   hourly_speed_allowance_h=min(v["allowance_h"] for v in rooms.values()))
    return rooms, metrics


def check(folder, viewer=None):
    raw = (folder / "search.json").read_bytes()
    saved = json.loads(raw)
    require(saved["search_complete"] and len(saved["candidates"]) == SIZES[folder.name], "Unexpected grid")
    digest = sha256(raw).hexdigest()
    data = dict(ledger_sha256=digest, profiles={}, values={})
    for n, row in enumerate(saved["candidates"], start=1):
        uid = row["id"]
        require(uid == f"C{n:05d}" and row["feasible"] == (not row["failures"]), "Invalid trial ID or screen")
        if not row["feasible"] and uid != saved["baseline_id"]:
            continue
        data["profiles"][uid], data["values"][uid] = check_trial(folder / uid, row)
    if viewer:
        section = viewer.read_text(encoding="utf8").split('<script id="data" type="application/json">')[1]
        study = json.loads(section.split("</script>", 1)[0])["cases"][folder.name]
        require(study["digest"] == digest, "Different study in viewer")
        for k in ("profiles", "values"):
            require(data[k] == study["hourly"][k], f"Different viewer {k}")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--viewer", type=Path, help="Also compare every selectable trial and the reference")
    args = parser.parse_args()
    print(json.dumps(check(args.folder, args.viewer), allow_nan=False))
