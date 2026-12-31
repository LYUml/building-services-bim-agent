"""Match occupied hours between comparable simulations. Never offset lost hours with gains."""

from collections import defaultdict
from contextlib import closing
from hashlib import sha256
import json
import sqlite3

import numpy as np

from bsa.issue_files import digest, locate

from . import annual_checks, hourly_meters

MODES = ("base", "near_rating", "ground", "partition")
TESTS = {"comfort": "vr_ms", "sensitivity": "sensitivity_ms"}
BASIS = (
    "operating_hours",
    "awake_hours",
    "met",
    "summer_clo",
    "winter_clo",
    "pmv_limit",
    "ppd_limit",
    "comfort_fraction",
    *TESTS.values(),
)


def signature(case):
    text = json.dumps(case["occupied_states"], sort_keys=True, separators=(",", ":"))
    return sha256(text.encode("ascii")).hexdigest()


def clock(s):
    slots = sorted(s["awake_hours"])
    if (
        not slots
        or any(type(h) is not int or not 1 <= h <= 24 for h in slots)
        or len(slots) != len(set(slots))
    ):
        raise ValueError("Invalid occupied hour endings")
    return [day * 24 + h for day in range(365) for h in slots]


def prior_states(previous, mode, case, s):
    """Read pre-trace issues from their signed SQL. No changes to the previous issue."""

    root = previous["root"]
    sql = locate(root, f"energy/{mode}/eplusout.sql")
    expected = case["sql_sha256"]
    if digest(sql) != expected:
        raise ValueError("Changed previous comfort database " + mode)
    previous["files"][sql] = expected
    results = {}
    with closing(sqlite3.connect(sql.as_uri() + "?mode=ro", uri=True)) as db:
        month, hour, val = hourly_meters.series(db)
        awake = np.isin(hour, s["awake_hours"])
        if not np.array_equal(val("OCCUPIED", "Schedule Value", ""), awake):
            raise ValueError("Previous occupied schedule " + mode)
        for key in case["zones"]:
            t = val(key, "Zone Mean Air Temperature", "C")
            mrt = val(key, "Zone Mean Radiant Temperature", "C")
            rh = val(key, "Zone Air Relative Humidity", "%")
            results[key] = {}
            for test, speed in TESTS.items():
                annual_checks.comfort(
                    t, mrt, rh, month, awake, s, s[speed], trace=(results[key], test)
                )
    if digest(sql) != expected:
        raise ValueError("Previous comfort evidence changed during review " + mode)
    return results


def validate(states, n, zone):
    if set(states) != TESTS.keys():
        raise ValueError("Missing occupied speed")
    for test, stream in states.items():
        ref = zone[test]
        if (
            not isinstance(stream, str)
            or len(stream) != n
            or set(stream) - set("PCW?")
            or ref["hours"] != n
            or stream.count("P") != ref["inside_hours"]
            or stream.count("?") != ref["unavailable_hours"]
        ):
            raise ValueError("Occupied states differ from annual totals")


def delta(old, new, hours, speed):
    groups = defaultdict(list)
    for stamp, a, b in zip(hours, old, new, strict=True):
        if a != b:
            groups[a + b].append(stamp)
    return dict(
        vr_ms=speed,
        before_h=old.count("P"),
        after_h=new.count("P"),
        lost_h=sum(len(v) for k, v in groups.items() if k[0] == "P"),
        gained_h=sum(len(v) for k, v in groups.items() if k[1] == "P"),
        transitions=dict(sorted(groups.items())),
    )


def compare(before, after, s, *, previous=None):
    """Thermal room keys, never the marks of parallel indoor units."""
    changes = {}
    old_s = previous["brief"]["simulation"] if previous else s
    different = [k for k in BASIS if old_s.get(k) != s.get(k)]
    if before["weather_sha256"] != after["weather_sha256"]:
        different.append("weather")
    unavailable = [m for m in MODES if bool(before.get(m)) != bool(after.get(m))]
    if different:
        return dict(different=different, unavailable=unavailable, cases={})
    hours = clock(s)
    for m in MODES:
        if not after.get(m) or m in unavailable:
            continue
        a, b = before[m], after[m]
        if (
            a["hours"] != 8760
            or b["hours"] != 8760
            or a["zones"].keys() != b["zones"].keys()
        ):
            raise ValueError("Different occupied scope " + m)
        prior = a.get("occupied_states")
        if prior is None and previous:
            prior = prior_states(previous, m, a, s)
        current = b.get("occupied_states")
        if (
            not prior
            or not current
            or prior.keys() != current.keys()
            or current.keys() != b["zones"].keys()
        ):
            raise ValueError("Missing occupied states " + m)
        changes[m] = {}
        for k in sorted(current):
            for case, states in ((a, prior), (b, current)):
                validate(states[k], len(hours), case["zones"][k])
                if any(case["zones"][k][t]["vr_ms"] != s[v] for t, v in TESTS.items()):
                    raise ValueError("Changed occupied speed " + k)
            changes[m][k] = {
                t: delta(prior[k][t], current[k][t], hours, s[v])
                for t, v in TESTS.items()
            }
    if "base" not in changes:
        raise ValueError("Missing primary comfort comparison")
    return dict(different=[], unavailable=unavailable, cases=changes)


def lost(zone):
    return any(item["lost_h"] for item in zone.values())


def protect(changes, affected):
    """Defer an elective change if a passing hour is lost outside the work."""
    if changes["different"] or changes["unavailable"]:
        raise ValueError("Control trial changed the comfort basis")
    return [
        f"{m} {key} lost occupied hours"
        for m, zones in changes["cases"].items()
        for key, zone in zones.items()
        if key not in affected and lost(zone)
    ]


def trial(previous, current, b, source):
    if (
        "occupied_states" not in previous["base"]
        and "occupied_states" not in current["base"]
    ):
        return {}
    return dict(
        hourly=dict(reference=source, **compare(previous, current, b["simulation"]))
    )


def revision(previous, after, brief, rooms, findings):
    if (
        "occupied_states" not in after["base"]
        or "operation" not in previous["annual"]["base"]
    ):
        return {}
    change = compare(previous["annual"], after, brief["simulation"], previous=previous)
    if change["different"] or change["unavailable"]:
        findings.append("Different comfort basis or missing comparison case")
    for m, zones in change["cases"].items():
        for k, zone in zones.items():
            if rooms[k]["retained"] and lost(zone):
                findings.append(f"{m} {k} lost occupied hours")
    return dict(comfort_changes=change)


def verify_current(change, report, s):
    """Check dates and directions against the present year. Full replay also binds the prior."""
    data = change.get("comfort_changes")
    if data is None:
        if "occupied_states" in report["base"] and "operation" in change:
            raise ValueError("Missing change in occupied comfort")
        return
    if data["different"]:
        if (
            data["cases"]
            or "Different comfort basis or missing comparison case"
            not in change["review"]
        ):
            raise ValueError("Incompatible comfort basis")
        return
    hours = clock(s)
    positions = {h: i for i, h in enumerate(hours)}
    if (
        set(data["cases"])
        != {m for m in MODES if report.get(m) and m not in data["unavailable"]}
        or "base" not in data["cases"]
    ):
        raise ValueError("Incomplete comfort cases")
    for m, zones in data["cases"].items():
        states = report[m]["occupied_states"]
        if zones.keys() != states.keys() or zones.keys() != change["rooms"].keys():
            raise ValueError("Incomplete comfort rooms")
        for k, zone in zones.items():
            validate(states[k], len(hours), report[m]["zones"][k])
            if zone.keys() != TESTS.keys():
                raise ValueError("Incomplete comfort checks")
            for t, row in zone.items():
                new = states[k][t]
                old = list(new)
                for pair, stamps in row["transitions"].items():
                    if len(pair) != 2 or set(pair) - set("PCW?"):
                        raise ValueError("Invalid occupied state")
                    for stamp in stamps:
                        if type(stamp) is not int or stamp not in positions:
                            raise ValueError("Invalid occupied time")
                        old[positions[stamp]] = pair[0]
                if delta("".join(old), new, hours, s[TESTS[t]]) != row:
                    raise ValueError(
                        "Occupied transition disagrees with current simulation " + k
                    )
            if (
                change["rooms"][k]["retained"]
                and lost(zone)
                and f"{m} {k} lost occupied hours" not in change["review"]
            ):
                raise ValueError("Missing retained room comfort finding " + k)
