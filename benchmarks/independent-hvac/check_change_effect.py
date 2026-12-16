"""Cross-check linked room load issues after independent annual verification."""

import math
from parity import read, require, sha


def impact(before, after, changed):
    rooms = before["rooms"]
    require(
        rooms
        and rooms.keys() == after["rooms"].keys()
        and changed <= rooms.keys()
        and before["hours"] == after["hours"] == 8760
        and before["occupied_h"] == after["occupied_h"] > 0
        and before["on_h"] == after["on_h"],
        "Changed annual population or reporting period",
    )
    result = {}
    for key in sorted(rooms):
        a, b = rooms[key], after["rooms"][key]
        if key not in changed:
            require(
                all(a[k] == b[k] for k in ("people", "targets", "required_outdoor_lps"))
                and abs(a["modelled_outdoor_lps"] - b["modelled_outdoor_lps"]) < 1e-5,
                "Unreleased outdoor duty or occupation " + key,
            )
        hours = before["occupied_h"]
        deltas = {}
        for field in ("comfort", "sensitivity"):
            x, y = a[field], b[field]
            require(
                x["vr_ms"] == y["vr_ms"] and x["hours"] == y["hours"] == hours,
                "Different comfort condition " + key,
            )
            deltas[field] = y["inside_hours"] - x["inside_hours"]
        result[key] = dict(
            released=key in changed,
            delta_kwh=b["hvac_kwh"] - a["hvac_kwh"],
            delta_room_peak_kw=b["peak_kw"] - a["peak_kw"],
            delta_unmet_h=b["unmet_h"] - a["unmet_h"],
            delta_compliant_h=deltas,
            new_failures=sorted(set(b["issues"]) - set(a["issues"])),
            cleared_failures=sorted(set(a["issues"]) - set(b["issues"])),
        )
    total = after["hvac_kwh"] - before["hvac_kwh"]
    require(
        math.isclose(
            total, math.fsum(v["delta_kwh"] for v in result.values()), abs_tol=1e-5
        ),
        "Revised room electricity does not reconcile",
    )
    return dict(
        delta_kwh=total,
        delta_coincident_peak_kw=after["peak_kw"] - before["peak_kw"],
        protected_kwh_change=math.fsum(
            r["delta_kwh"] for r in result.values() if not r["released"]
        ),
        protected_new_failures=sorted(
            k for k, r in result.items() if not r["released"] and r["new_failures"]
        ),
        rooms=result,
    )


def compare(previous, changed, released):
    runs = []
    for folder in (previous, changed):
        path = folder / "annual.json"
        token = read(folder / "routed-issue.json")["annual"]["sha256"]
        require(sha(path) == token, "Changed annual index")
        data = read(path)
        runs.append(data)
    first, last = runs
    require(
        first["epw_sha256"] == last["epw_sha256"]
        and first["issued"].keys() == last["issued"].keys() == {"declared", "outdoors"},
        "Different climate or envelope scenarios",
    )
    result = {}
    for case, a in first["issued"].items():
        b = last["issued"][case]
        require(a["engine"] == b["engine"], "Inconsistent simulation engine")
        result[case] = impact(a["result"], b["result"], set(released))
    return result
