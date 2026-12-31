"""Compare like-for-like annual results across sealed room load issues."""

from pathlib import Path
import math

from bsa.module_contract import read_json
from bsa.issue_files import digest, save

BOUNDARIES = ("declared", "outdoors")
SPEEDS = ("comfort", "sensitivity")


def conditions(x, y, occupied, key):
    change = {}
    for speed in SPEEDS:
        a, b = x[speed], y[speed]
        if a["vr_ms"] != b["vr_ms"] or any(
            v["hours"] != occupied
            or not 0
            <= v["inside_hours"]
            <= occupied - v["unavailable_hours"]
            <= occupied
            for v in (a, b)
        ):
            raise ValueError("Changed comfort boundary in " + key)
        change[speed] = b["inside_hours"] - a["inside_hours"]
    return change


def compare_case(old, new, released, holds):
    """Reject newly failing protected rooms before drawing a revised system."""
    a, b = old["result"], new["result"]
    if (
        old["engine"] != new["engine"]
        or a["hours"] != 8760
        or a["occupied_h"] <= 0
        or any(a[k] != b[k] for k in ("hours", "occupied_h", "on_h"))
        or a["rooms"].keys() != b["rooms"].keys()
        or not released
        or not released <= b["rooms"].keys()
    ):
        raise ValueError("Annual load change has different rooms, engine or hours")
    for record in (a, b):
        if not math.isclose(
            math.fsum(v["hvac_kwh"] for v in record["rooms"].values()),
            record["hvac_kwh"],
            abs_tol=1e-5,
            rel_tol=0,
        ):
            raise ValueError(
                "Sum of simulated room electricity differs from system total"
            )
    rows = {}
    for key, y in sorted(b["rooms"].items()):
        x = a["rooms"][key]
        changed = key in released
        if x["units"]["Local"]["tag"] != y["units"]["Local"]["tag"]:
            raise ValueError("Local unit identity changed " + key)
        if not changed and (
            any(x[k] != y[k] for k in ("people", "targets", "required_outdoor_lps"))
            or not abs(x["modelled_outdoor_lps"] - y["modelled_outdoor_lps"]) < 1e-5
        ):
            raise ValueError("Unreleased demand or control changed " + key)
        extra = sorted(set(y["issues"]) - set(x["issues"]))
        if not changed and extra:
            holds.append(
                dict(
                    room=key,
                    unit=y["units"]["Local"]["tag"],
                    reason="New thermal failures",
                    items=extra,
                )
            )
        rows[key] = dict(
            released=changed,
            delta_kwh=y["hvac_kwh"] - x["hvac_kwh"],
            delta_room_peak_kw=y["peak_kw"] - x["peak_kw"],
            delta_unmet_h=y["unmet_h"] - x["unmet_h"],
            delta_compliant_h=conditions(x, y, b["occupied_h"], key),
            new_failures=extra,
            cleared_failures=sorted(set(x["issues"]) - set(y["issues"])),
        )
    for kind in ("missing_paths", "missing_plant", "wet_without_drain"):
        if new_gaps := sorted(set(b[kind]) - set(a[kind])):
            holds.append(dict(reason=kind, items=new_gaps))
    return dict(
        delta_kwh=b["hvac_kwh"] - a["hvac_kwh"],
        delta_coincident_peak_kw=b["peak_kw"] - a["peak_kw"],
        protected_kwh_change=math.fsum(
            r["delta_kwh"] for r in rows.values() if not r["released"]
        ),
        protected_new_failures=sorted(
            k for k, r in rows.items() if not r["released"] and r["new_failures"]
        ),
        rooms=rows,
    )


def evaluate(out, folder, order, annual):
    """Prior package validated by routed_revision.bind. Rebind the exact two indexes."""
    receipt = Path(folder) / "routed-issue.json"
    ledger = Path(folder) / "annual.json"
    if digest(receipt) != order["previous_sha256"]:
        raise ValueError("Prior delivery replaced during annual review")
    source = read_json(receipt)["annual"]["sha256"]
    if digest(ledger) != source:
        raise ValueError("Changed previous simulation ledger")
    before = read_json(ledger)
    if digest(ledger) != source or digest(receipt) != order["previous_sha256"]:
        raise ValueError("Annual comparison input changed")
    after = annual["combined"]
    if (
        before["epw_sha256"] != annual["epw_sha256"]
        or before["issued"].keys() != after.keys()
        or set(after) != set(BOUNDARIES)
    ):
        raise ValueError("Different study weather or missing operating boundary")
    cases = {}
    holds = {}
    for case in BOUNDARIES:
        faults = []
        cases[case] = compare_case(
            before["issued"][case], after[case], set(order["loads"]), faults
        )
        if faults:
            holds[case] = faults
    if holds:
        save(
            out / "impact-hold.json",
            dict(
                previous_sha256=order["previous_sha256"],
                previous_annual_sha256=source,
                cases=cases,
                holds=holds,
            ),
        )
        raise ValueError(
            "New service gap or protected room failure. Review impact-hold.json"
        )
    return dict(previous_annual_sha256=source, cases=cases)


def signed(v, places):
    return f"{v:+.{places}f}" if round(v, places) else f"{0:.{places}f}"


def pages(book, plan, annual, change):
    """Changes refer to the preceding issued design. Trial outcomes follow separately."""
    cfg = plan["room_layout"]["brief"]["simulation"]
    totals = []
    rooms = []
    for case in BOUNDARIES:
        r = change["cases"][case]
        new = annual["issued"][case]["result"]
        totals.append(
            [
                case.title(),
                f"{new['hvac_kwh'] - r['delta_kwh']:.3f}",
                f"{new['hvac_kwh']:.3f}",
                signed(r["delta_kwh"], 3),
                f"{new['peak_kw'] - r['delta_coincident_peak_kw']:.3f}",
                f"{new['peak_kw']:.3f}",
                signed(r["delta_coincident_peak_kw"], 3),
                signed(r["protected_kwh_change"], 3),
            ]
        )
        for key, v in r["rooms"].items():
            data = new["rooms"][key]
            rooms.append(
                [
                    case.title(),
                    key,
                    data["units"]["Local"]["tag"],
                    "Changed" if v["released"] else "Protected",
                    signed(v["delta_kwh"], 3),
                    signed(v["delta_room_peak_kw"], 3),
                    signed(v["delta_unmet_h"], 2),
                    *[signed(v["delta_compliant_h"][s], 0) for s in SPEEDS],
                    "Review"
                    if data["issues"]
                    or data["pending"]
                    or any(
                        m["tag"] in new["wet_without_drain"]
                        for m in data["units"].values()
                    )
                    else "Clear",
                ]
            )
    book.bottom = 595
    book.rows(
        "Effect of the room load order",
        "Issued minus previous. Peaks use coincident hourly system loads. Held kWh is the change across protected rooms.",
        [42, 131, 224, 317, 408, 493, 580, 673],
        [
            "Boundary",
            "Prior kWh",
            "Issued kWh",
            "Change kWh",
            "Prior kW",
            "Issued kW",
            "Change kW",
            "Held kWh",
        ],
        totals,
    )
    book.rows(
        "Changes since the previous issue",
        f"Room peaks in kW. A and B count changes in comfort hours at {cfg['vr_ms']:g} and {cfg['sensitivity_ms']:g} m/s. Review covers thermal and service gaps.",
        [42, 127, 181, 253, 334, 419, 494, 575, 640, 709],
        [
            "Boundary",
            "Room",
            "Unit",
            "Scope",
            "HVAC kWh",
            "Peak kW",
            "Unmet h",
            "A h",
            "B h",
            "Checks",
        ],
        rooms,
    )
