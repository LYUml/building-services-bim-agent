"""Check detailed heat and cool records by civil date and local hour on reopened issues."""

from contextlib import closing
from datetime import date
import json
import math
from pathlib import Path
import sqlite3
import sys

from pypdf import PdfReader

from check_program import read, require, sha


def verify_steps(db, zone, *, water=False):
    """Assign every solver record by its timestamp, independently of insertion order."""
    rows = db.execute("""
        SELECT TimeIndex, Month,Day,Hour,Minute,IntervalType FROM Time
        WHERE IntervalType IN (-1,1) AND COALESCE(WarmupFlag,0)=0 ORDER BY TimeIndex
    """).fetchall()
    stamps = []
    steps = []
    hourly = []
    for idx, m, d, h, minute, level in rows:
        hour = (date(2025, m, d) - date(2025, 1, 1)).days * 24 + h + int(minute != 0)
        if level == 1:
            require(hour == len(hourly) + 1 and minute == 0, "Calendar")
            hourly.append(idx)
        else:
            stamps.append(hour)
            steps.append(idx)
    require(
        len(hourly) == 8760 and sorted(set(stamps)) == list(range(1, 8761)),
        "Incomplete HVAC year",
    )

    def meter(unit, name):
        data = dict(
            db.execute(
                """
            SELECT ReportingFrequency,ReportDataDictionaryIndex FROM ReportDataDictionary
            WHERE KeyValue=? AND Name=? AND Units='J'
        """,
                (
                    zone + " EMITTER"
                    if unit == "WATER"
                    else zone + " PTHP " + unit + " COIL",
                    name,
                ),
            )
        )
        output = []
        for freq, ids in (("HVAC System Timestep", steps), ("Hourly", hourly)):
            rows = db.execute(
                "SELECT TimeIndex,Value FROM ReportData WHERE ReportDataDictionaryIndex=? ORDER BY TimeIndex",
                (data[freq],),
            )
            values = []
            for t, (i, v) in zip(ids, rows, strict=True):
                require(
                    t == i and math.isfinite(v) and v >= 0, "Meter mismatch " + zone
                )
                values.append(v)
            output.append(values)
        return output

    heating, hour_heat = (
        meter("WATER", "Baseboard Hot Water Energy")
        if water
        else meter("HEATING", "Heating Coil Heating Energy")
    )
    cooling, hour_cool = meter("COOLING", "Cooling Coil Total Cooling Energy")
    events = []
    total_heat = total_cool = overlap = hours = 0
    i = 0
    for h, (heat, cool) in enumerate(zip(hour_heat, hour_cool, strict=True), 1):
        start = i
        count = 0
        first = None
        while i < len(stamps) and stamps[i] == h:
            x, y = heating[i], cooling[i]
            if x > 0 and y > 0:
                count += 1
                total_heat += x
                total_cool += y
                first = first or "both"
            elif x > 0 or y > 0:
                first = first or ("heat" if x else "cool")
            i += 1
        require(
            i > start
            and math.isclose(math.fsum(heating[start:i]), heat, abs_tol=1e-6)
            and math.isclose(math.fsum(cooling[start:i]), cool, abs_tol=1e-6),
            "Invalid hourly reconciliation",
        )
        if heat > 0 and cool > 0:
            events.append(
                dict(
                    hour_ending=h,
                    first=first,
                    overlap_steps=count,
                    heating_j=heat,
                    cooling_j=cool,
                )
            )
        hours += int(count > 0)
        overlap += count
    require(i == len(steps), "Residual HVAC records")
    return dict(
        steps=i,
        hours=events,
        same_step_h=hours,
        same_step_count=overlap,
        separate_steps_h=len(events) - hours,
        heating_overlap_kwh=total_heat / 3.6e6,
        cooling_overlap_kwh=total_cool / 3.6e6,
    )


def verify(root):
    info = read(root / "issue.json")
    plan = read(root / "plan.json")
    require(info["sha256"]["Proposal"] == sha(root / "plan.json"), "Plan")
    study = plan["control_study"]
    zones = {r["key"] for r in read(root / "inputs/building.json")["zones"]}
    report = root / "Performance.pdf"
    require(sha(report) == info["report_sha256"], "Report")
    text = " ".join(
        " ".join(page.extract_text() for page in PdfReader(report).pages).split()
    )
    require(f"Selected case {study['selected'] + 1}." in text, "Report selection")
    result = {}
    for i, attempt in enumerate([*study["attempts"], None]):
        if attempt is not None and "cases" not in attempt:
            require(attempt["reasons"] and i != study["selected"], "Absent model")
            continue
        folder = root / "energy" if attempt is None else root / "Control" / str(i)
        name = "installed" if attempt is None else str(i)
        ix = study["selected"] if attempt is None else i
        slot = study["attempts"][ix]
        annual = read(folder / "annual.json")
        expected = (
            info["sha256"]["Annual"] if attempt is None else slot["annual_sha256"]
        )
        require(sha(folder / "annual.json") == expected, "Annual hash")
        result[name] = {}
        for m, tag in (("base", "P"), ("near_rating", "R")):
            sql = folder / m / "eplusout.sql"
            require(sha(sql) == annual[m]["sql_sha256"], "SQL hash")
            require(set(annual[m]["coil_steps"]) == zones, "Coverage")
            records = result[name][m] = {}
            with closing(
                sqlite3.connect(sql.resolve().as_uri() + "?mode=ro", uri=True)
            ) as db:
                for k in sorted(zones):
                    q = verify_steps(db, k)
                    expected = slot["cases"][m]["coil_steps"][k]
                    require(
                        annual[m]["coil_steps"][k] == expected,
                        "Installation or trial mismatch",
                    )
                    require(
                        all(
                            (
                                math.isclose(expected[t], v, abs_tol=1e-9)
                                if t.endswith("kwh")
                                else expected[t] == v
                            )
                            for t, v in q.items()
                        ),
                        "Step evidence " + k,
                    )
                    first = next(
                        (r["hour_ending"] for r in q["hours"] if r["overlap_steps"]),
                        "-",
                    )
                    line = f"{ix + 1} {tag} {k} {q['steps']} {len(q['hours'])} {q['separate_steps_h']} {q['same_step_h']} {q['same_step_count']} {first} {q['heating_overlap_kwh']:.3f} / {q['cooling_overlap_kwh']:.3f}"
                    require(text.count(line) == 1, "Report row " + k)
                    records[k] = [
                        q["steps"],
                        q["separate_steps_h"],
                        q["same_step_count"],
                    ]
                    if "minute_reference" in slot:
                        require(
                            ix != study["selected"] and slot["reasons"],
                            "Minute reference selection",
                        )
                    elif ix:
                        reference = 0
                        if "radiant" in slot:
                            water = study["radiant"]
                            reference = water["baseline"]
                            paired = water.get("refinement", {})
                            if any(t["index"] == ix for t in paired.get("trials", [])):
                                reference = paired["reference"]
                        was = study["attempts"][reference]["cases"][m]["coil_steps"][k]
                        if any(
                            q[t] > was[t] + 1e-8
                            for t in (
                                "same_step_h",
                                "same_step_count",
                                "heating_overlap_kwh",
                                "cooling_overlap_kwh",
                            )
                        ):
                            require(
                                attempt is not None
                                and ix != study["selected"]
                                and f"{m} {k} same-step heating and cooling"
                                in attempt["reasons"],
                                "Adopted overlap regression",
                            )
    return result


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]))))
