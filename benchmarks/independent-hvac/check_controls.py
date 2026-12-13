"""Independent read-only check for the three 523 development issues. No BSA imports."""

import json
import math
import sqlite3
import sys
from contextlib import closing
from importlib.metadata import version
from pathlib import Path

import numpy as np
from pythermalcomfort.models import pmv_ppd_iso
from pypdf import PdfReader

from check_program import run, read, require, sha


def hourly(db, k, name):
    observations = db.execute(
        """SELECT t.Month, t.Hour, r.Value FROM ReportData r
           JOIN ReportDataDictionary d USING(ReportDataDictionaryIndex)
           JOIN Time t USING(TimeIndex)
           WHERE d.KeyValue IS ? AND d.Name=? AND d.ReportingFrequency='Hourly'
           ORDER BY t.TimeIndex""",
        (k, name),
    ).fetchall()
    require(
        len(observations) == 8760
        and all(v[1] == i % 24 + 1 for i, v in enumerate(observations)),
        name,
    )
    return np.array(observations).T


def verify_sql(path, mode, energy_report, setpoints):
    sql = path / mode / "eplusout.sql"
    dest = energy_report[mode]
    require(sha(sql) == dest["sql_sha256"], "SQL integrity")
    stats = {}
    with closing(sqlite3.connect(sql.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        demand = hourly(db, None, "Electricity:Facility")[2] / 3600000
        require(math.isclose(sum(demand), dest["total_kwh"], abs_tol=1e-6), "meter")
        for k, temp in setpoints.items():
            for operating, value in (("Heating", temp), ("Cooling", 24)):
                trace = hourly(
                    db, k, "Zone Thermostat " + operating + " Setpoint Temperature"
                )[2]
                require(np.max(np.abs(trace - value)) < 1e-6, k + " " + operating)
            month, hour, dbt = hourly(db, k, "Zone Mean Air Temperature")
            use = (9 <= hour) & (hour <= 17)
            rad = hourly(db, k, "Zone Mean Radiant Temperature")[2]
            humidity = hourly(db, k, "Zone Air Relative Humidity")[2]
            clo = np.where((month >= 5) & (month <= 9), 0.6, 1.0)
            require(use.sum() == 3285, "occupied hours")
            passed = []
            for speed, var in ((0.1, "comfort"), (0.2, "sensitivity")):
                ans = pmv_ppd_iso(
                    tdb=dbt[use],
                    tr=rad[use],
                    vr=speed,
                    rh=humidity[use],
                    met=1.1,
                    clo=clo[use],
                    round_output=False,
                    limit_inputs=True,
                )
                count = int(np.sum((np.abs(ans.pmv) <= 0.5) & (ans.ppd <= 10)))
                actual = dest["zones"][k][var]
                require(
                    count == actual["inside_hours"]
                    and actual["hours"] == 3285
                    and int(np.sum(~np.isfinite(ans.pmv)))
                    == actual["unavailable_hours"],
                    f"{path.name}/{mode}/{k}/{speed} {count} vs {actual['inside_hours']}",
                )
                passed.append(count)
            stats[k] = passed
    return dict(kwh=float(demand.sum()), passed=stats)


def review(root, name, count, allowance):
    d = root / name / "issued"
    original = read(d / "Control/original.json")
    plan = read(d / "plan.json")
    decision = plan["control_study"]
    authority = read(d / "inputs/brief.json")["control_study"]
    require(
        authority["max_extra_kwh"] == allowance
        and authority["heating_c"] == [23.1, 23.2, 23.5]
        and decision["source"] == authority["source"],
        "project limits",
    )
    require(
        sha(d / "Control/original.json") == decision["original_sha256"]
        and original["choices"] == plan["choices"],
        "original decisions",
    )
    sims = 0
    options = []
    for i, temp in enumerate([23.0] if count == 5 else [23.0, 23.1, 23.2, 23.5]):
        folder = d / "Control" / str(i)
        require(
            sha(folder / "annual.json") == decision["attempts"][i]["annual_sha256"],
            "option identity",
        )
        readings = read(folder / "annual.json")
        cases = [
            verify_sql(folder, k, readings, dict(Z001=temp, Z002=23))
            for k in ("base", "near_rating")
        ]
        sims += 2
        options.append(cases)
    require(len(options) == len(decision["attempts"]), "attempt count")
    valid = [
        i
        for i, pair in enumerate(options)
        if all(
            q["kwh"] - a["kwh"] <= allowance
            and all(
                min(hours) >= 2628
                and all(x >= y for x, y in zip(hours, a["passed"][k], strict=True))
                for k, hours in q["passed"].items()
            )
            for q, a in zip(pair, options[0], strict=True)
        )
    ]
    selection = min(valid, key=lambda i: options[i][0]["kwh"]) if valid else 0
    require(decision["selected"] == selection, "control decision")
    setpoints = dict(Z001=[23, 23.1, 23.2, 23.5][selection], Z002=23)
    result = run(root, count, name=name, setpoints=setpoints)
    require(sha(d / "plan.json") == result["hashes"]["Proposal"], "proposal integrity")
    annual = read(d / "energy/annual.json")
    for i, mode in enumerate(("base", "near_rating", "alternative", "reference")):
        temperatures = dict(Z001=22, Z002=22) if mode == "reference" else setpoints
        actual = verify_sql(d / "energy", mode, annual, temperatures)
        sims += 1
        if i < 2:
            require(actual == options[selection][i], "final replay")
    pdf = " ".join(
        " ".join(
            p.extract_text() for p in PdfReader(d / "Performance.pdf").pages
        ).split()
    )
    for k in setpoints:
        values = [
            str(q["passed"][k][1])
            for pair in zip(options[0], options[selection], strict=True)
            for q in pair
        ]
        require(
            " ".join([k, "23", str(setpoints[k]), "3285", *values]) in pdf,
            "report changes " + k,
        )
    release = read(d / "issue.json")
    require(
        bool(release["control_study"]["hold"]) == (not valid)
        and release["comfort_review"] == ([] if valid else ["Z001"]),
        "hold",
    )
    require(
        f"COMFORT AT BOTH SPEEDS {2 if valid else 1} / 2 rooms" in pdf, "report cover"
    )
    require(
        result["review"] == ({} if valid else {"air_speed_sensitivity": 1}),
        "BCF status",
    )
    return dict(
        case=name,
        headcount=count,
        extra_kwh_limit=allowance,
        options=options,
        choice=selection,
        settings_c=setpoints,
        hold=not valid,
        sql_runs=sims,
        issue_sha256=sha(d / "issue.json"),
        report_sha256=result["report"],
        revit_exit=result["native_exit"],
    )


def verify(root):
    results = [
        review(root, *a)
        for a in [("normal", 1, 30), ("revised", 5, 30), ("limit", 1, 1)]
    ]
    change = read(root / "revised/issued/issue.json")["revision"]
    require(
        change["previous_issue_sha256"] == results[0]["issue_sha256"]
        and change["retained"] == ["Z002"]
        and change["modified"] == ["Z001"]
        and not change["findings"],
        "revision tracking",
    )
    return dict(
        scope="Known 523, illustrative settings, simulated speed and ventilation. No field or blind delivery credit.",
        pmv_ppd_iso=version("pythermalcomfort"),
        zone_hours=sum(r["sql_runs"] for r in results) * 2 * 8760,
        issues=results,
    )


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), indent=2, allow_nan=False))
