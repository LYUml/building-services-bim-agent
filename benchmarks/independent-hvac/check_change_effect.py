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


def printed_change(first, last, observed, claimed, prior, fields):
    """Validate every issued difference against the previously verified zone records."""
    require(
        claimed == dict(previous_annual_sha256=prior, cases=observed)
        and fields.count("Effect of the room load order") == 1
        and "Changes since the previous issue" in fields,
        "Load change evidence or report headings",
    )

    def signed(v, d=3):
        if abs(round(v, d)) == 0:
            return format(0, f".{d}f")
        return format(v, f"+.{d}f")

    def once(row):
        require(
            sum(
                fields[j : j + len(row)] == row
                for j, cell in enumerate(fields)
                if cell == row[0]
            )
            == 1,
            "Printed annual change " + " / ".join(row[:3]),
        )

    for case, delta in observed.items():
        a, b = [s["issued"][case]["result"] for s in (first, last)]
        require(
            not delta["protected_new_failures"]
            and all(
                set(b[k]) <= set(a[k])
                for k in ("missing_paths", "missing_plant", "wet_without_drain")
            ),
            "New service or protected zone failure " + case,
        )
        require(
            case.title() + " / Control trials within this issue" in fields,
            "Missing control trial label " + case,
        )
        once(
            [
                case.title(),
                f"{a['hvac_kwh']:.3f}",
                f"{b['hvac_kwh']:.3f}",
                signed(delta["delta_kwh"]),
                f"{a['peak_kw']:.3f}",
                f"{b['peak_kw']:.3f}",
                signed(delta["delta_coincident_peak_kw"]),
                signed(delta["protected_kwh_change"]),
            ]
        )
        incomplete = (
            set(b["missing_paths"]) | set(b["missing_plant"]) | set(b["failed"])
        )
        for key, x in delta["rooms"].items():
            devices = b["rooms"][key]["units"]
            wet = any(v["tag"] in b["wet_without_drain"] for v in devices.values())
            once(
                [
                    case.title(),
                    key,
                    devices["Local"]["tag"],
                    "Changed" if x["released"] else "Protected",
                    signed(x["delta_kwh"]),
                    signed(x["delta_room_peak_kw"]),
                    signed(x["delta_unmet_h"], 2),
                    *[
                        signed(x["delta_compliant_h"][s], 0)
                        for s in ("comfort", "sensitivity")
                    ],
                    "Review" if wet or key in incomplete else "Clear",
                ]
            )


def compare(previous, changed, released, *, delta=None, link=None, fields=()):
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
    # The preceding issues predate this table. A new receipt, ledger or heading
    # binds the other two so a partial deletion cannot bypass validation.
    detail = (delta or {}).get("annual_change")
    prior = (link or {}).get("previous_annual_sha256")
    if (
        detail is not None
        or prior is not None
        or "Effect of the room load order" in fields
    ):
        require(
            prior == sha(previous / "annual.json"), "Prior annual comparison digest"
        )
        printed_change(first, last, result, detail, prior, fields)
    return result
