"""Read the two four-storey issues and cross-check annual controls without importing BSA."""

import json
import sys
from collections import Counter
from pathlib import Path
from importlib.metadata import version

from pypdf import PdfReader

from check_controls import verify_sql
from check_details import check
from check_program import read, require, sha

KEYS = [f"Z{i:03}" for i in range(1, 9)]
MODES = ("base", "near_rating")
TEMPS = [23, 23.1, 23.2, 23.5]


def physical(data):
    """Ignore regenerated object identifiers. Retain port geometry and neighbours."""

    def item(v):
        ports = sorted(v["ports"], key=lambda x: (x["owners"], x["xyz"]))
        return {k: val for k, val in v.items() if k not in ("uid", "ports")} | {
            "ports": ports
        }

    return [
        {k: item(v) for k, v in group["items"].items()}
        for group in (data, data["services"])
    ]


def check_annual(original, d, decision):
    before = read(original / "energy/annual.json")
    options = []
    for i, temp in enumerate(TEMPS):
        root = d / "Control" / str(i)
        record = decision["attempts"][i]
        require(
            sha(root / "annual.json") == record["annual_sha256"]
            and record["heating_c"] == temp,
            "option digest",
        )
        reports = read(root / "annual.json")
        case = {}
        for mode in MODES:
            report = reports[mode]
            previous = before[mode]
            result = verify_sql(
                root, mode, reports, dict.fromkeys(KEYS, 23) | {"Z002": temp}
            )
            if i == 0:
                require(
                    report["total_kwh"] == previous["total_kwh"]
                    and all(
                        room[k] == previous["zones"][z][k]
                        for z, room in report["zones"].items()
                        for k in (
                            "comfort",
                            "sensitivity",
                            "unmet_heating_h",
                            "unmet_cooling_h",
                        )
                    ),
                    "baseline repeat",
                )
            require(set(report["zones"]) == set(KEYS), "room inventory")
            result.update(
                new_warnings=sum(
                    (
                        Counter(report["warnings"]) - Counter(previous["warnings"])
                    ).values()
                ),
                unmet_h=sum(
                    room["unmet_heating_h"] + room["unmet_cooling_h"]
                    for room in report["zones"].values()
                ),
            )
            case[mode] = result
        options.append(case)
    eligible = [
        i
        for i, case in enumerate(options)
        if all(
            c["kwh"] <= options[0][mode]["kwh"] + 30
            and not c["new_warnings"]
            and c["unmet_h"] == 0
            and all(
                all(
                    n >= max(2628, was)
                    for n, was in zip(
                        values, options[0][mode]["passed"][k], strict=True
                    )
                )
                for k, values in c["passed"].items()
            )
            for mode, c in case.items()
        )
    ]
    require(eligible, "viable change")
    winner = min(eligible, key=lambda n: tuple(options[n][m]["kwh"] for m in MODES))
    require(
        len(decision["attempts"]) == 4
        and winner == decision["selected"]
        and decision["heat_c"] == {"Z002": TEMPS[winner]},
        "selected control",
    )
    final = read(d / "energy/annual.json")
    for mode in (*MODES, "alternative", "reference"):
        temps = (
            dict.fromkeys(KEYS, 22)
            if mode == "reference"
            else dict.fromkeys(KEYS, 23) | decision["heat_c"]
        )
        result = verify_sql(d / "energy", mode, final, temps)
        if mode in MODES:
            require(
                all(v == options[winner][mode][k] for k, v in result.items()),
                "final " + mode,
            )
            require(
                all(
                    result["passed"][k] == options[0][mode]["passed"][k]
                    for k in KEYS
                    if k != "Z002"
                ),
                "other rooms",
            )
    return options, eligible, winner


def verify(root):
    original = root / "issues/1050/issued"
    d = root / "control1050/issued"
    previous, actual = check(original), check(d)
    require(
        previous["occurrence"] == {"air_speed_sensitivity": 1}
        and actual["occurrence"] == {},
        "coordination findings",
    )
    info = read(d / "issue.json")
    require(
        info["revision"]["previous_issue_sha256"] == sha(original / "issue.json")
        and sorted(info["revision"]["retained"]) == KEYS
        and not info["revision"]["findings"],
        "revision receipt",
    )
    require(
        sha(d / "inputs/building.json") == sha(original / "inputs/building.json"),
        "survey",
    )
    b = read(d / "inputs/brief.json")
    cfg = b.pop("control_study")
    require(
        b == read(original / "inputs/brief.json")
        and cfg["max_extra_kwh"] == 30
        and cfg["heating_c"] == TEMPS[1:],
        "brief delta",
    )
    plan = read(d / "plan.json")
    decision = plan["control_study"]
    require(
        sha(d / "Control/original.json") == decision["original_sha256"]
        and decision["targets"] == ["Z002"]
        and plan["choices"] == read(original / "plan.json")["choices"],
        "plan and room targets",
    )
    before, after = [read(r / "reopened.json") for r in (original, d)]
    require(
        physical(before) == physical(after), "equipment, pipes, terminals and ducts"
    )
    marks = set(after["items"]) | set(after["services"]["items"])
    require(len(marks) == 80, "marks")
    options, eligible, winner = check_annual(original, d, decision)
    body = " ".join(
        " ".join(
            p.extract_text() for p in PdfReader(d / "Performance.pdf").pages
        ).split()
    )
    require("COMFORT AT BOTH SPEEDS 8 / 8 rooms" in body, "revised report")
    for k in KEYS:
        temp = TEMPS[winner] if k == "Z002" else 23
        require(
            after["survey"]["control"][k] == f"Heat {temp} C / Cool 24 C / Proposed",
            "room property " + k,
        )
        values = [
            str(options[i][m]["passed"][k][1]) for m in MODES for i in (0, winner)
        ]
        require(
            " ".join([k, "23", str(temp), "3285", *values]) in body,
            "report control schedule " + k,
        )
    heat = [
        {v["key"]: v["heating_w"] for v in read(t / "verified.json")}
        for t in (original, d)
    ]
    require(
        {k for k in KEYS if heat[0][k] != heat[1][k]} == {"Z002"}
        and heat[1]["Z002"] > heat[0]["Z002"],
        "recomputed heating",
    )
    return dict(
        scope="1050, development issue. Authorised simulation scenarios, assumed occupied-zone air speeds, no field or competitive credit.",
        pmv_ppd_iso=version("pythermalcomfort"),
        sql_runs=12,
        zone_hours=12 * 8 * 8760,
        unchanged_physical_marks=len(marks),
        reopened_sheets=actual["sheets"],
        heat_duty_w=[r["Z002"] for r in heat],
        revised_zone="Z002",
        unchanged_comfort_counts=7,
        eligible_c=[TEMPS[n] for n in eligible],
        selected_c=TEMPS[winner],
        options=[
            dict(
                heating_c=t,
                **{
                    m: dict(
                        kwh=r["kwh"],
                        inside_hours=r["passed"]["Z002"],
                        unmet_h=r["unmet_h"],
                        new_warnings=r["new_warnings"],
                    )
                    for m, r in q.items()
                },
            )
            for t, q in zip(TEMPS, options, strict=True)
        ],
        issue_sha256=[sha(t / "issue.json") for t in (original, d)],
        report_sha256=actual["report_sha256"],
        revit_sha256=actual["revit_sha256"],
        revit_exit=actual["revit_exit"],
        construction_approved=actual["construction_approved"],
    )


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), indent=2, allow_nan=False))
