"""Recompute exposure from the surveyed rack and hourly SQL, independently of BSA."""

import argparse
from contextlib import closing
import csv
import json
import math
from pathlib import Path
import runpy
import sqlite3

from pypdf import PdfReader
import ezdxf

HERE = Path(__file__).resolve().parent
v = runpy.run_path(str(HERE.parent / "split-system/verify.py"))
read, sha, require = v["read"], v["sha"], v["require"]
judge = runpy.run_path(str(HERE / "judge.py"))["review"]


def counts(db, station, room, along):
    u, v = along
    azimuth = math.degrees(math.atan2(v, -u)) % 360
    rows = db.execute(
        """
       SELECT t.Month,t.Day,t.Hour,
              sum(case when dd.Name='Cooling Coil Total Cooling Energy' then rd.Value else 0 end),
              sum(case when dd.Name='Heating Coil Heating Energy' then rd.Value else 0 end),count(*)
       FROM ReportData rd JOIN ReportDataDictionary dd USING(ReportDataDictionaryIndex)
       JOIN Time t USING(TimeIndex)
       WHERE dd.ReportingFrequency='Hourly' AND dd.Units='J'
         AND ((dd.KeyValue=? AND dd.Name='Cooling Coil Total Cooling Energy')
          OR (dd.KeyValue=? AND dd.Name='Heating Coil Heating Energy'))
       GROUP BY t.TimeIndex ORDER BY t.TimeIndex
    """,
        (room + " PTHP COOLING COIL", room + " PTHP HEATING COIL"),
    )
    active = opposing = axial = cooling = heating = 0
    for (month, day, hour, ac, h, count), sample in zip(rows, station, strict=True):
        require(
            count == 2 and [month, day, hour] == list(map(int, sample[1:4])),
            "EPW clock",
        )
        deg, speed = map(float, sample[20:22])
        require(0 <= deg <= 360 and 0 <= speed <= 40, "complete station")
        if ac <= 0 and h <= 0:
            continue
        active += 1
        a = math.radians(deg)
        component = speed * (v * math.sin(a) - u * math.cos(a))
        if speed >= 5 and component > 1e-9:
            opposing += 1
            if component >= 5 - 1e-9:
                axial += 1
                cooling += ac > 0
                heating += h > 0
    return dict(
        discharge_deg=azimuth,
        operating_hours=active,
        opposing_hours=opposing,
        component_hours=axial,
        cooling_hours=cooling,
        heating_hours=heating,
    )


def verify(source, option, c, record):
    m, b = source / "building.json", source / "brief.json"
    hashes = [sha(m), sha(b)]
    require(hashes == [c["input"], record["frozen"]["brief"]], "sealed inputs")
    model, brief = read(m), read(b)
    d = option / "issued"
    pkg = read(d / "issue.json")
    ids = pkg["sha256"]
    require(
        pkg["revit_exit"] == 0
        and pkg["outdoor_wind_review"] == "review"
        and not pkg["construction_approved"],
        "status",
    )
    require(
        [ids["Model"], ids["Brief"]] == hashes
        and ids["Proposal"] == sha(d / "plan.json") == sha(option / "plan.json"),
        "new proposal",
    )
    p = read(d / "plan.json")
    grade = judge(model, brief, p, hashes)
    require(grade["passed"], "placement")
    result = v["verify"](d, model, brief, grade)
    require(
        not any(
            result[k] for k in ("checks_failed", "review", "warnings", "field_verified")
        ),
        "native",
    )
    totals = exposure(d, model, brief, p)
    return dict(
        building=c["building"],
        checks=grade["checks"],
        quality=grade["quality"],
        wind=totals,
        receiver_dba=grade["worst_dba"],
        revit_exit=pkg["revit_exit"],
        model=result["model"],
        sheets=result["dwgs"],
        plots=result["plots"],
        pages=result["pages"],
        report=result["report"],
        editable=result["editable"],
        pipe_edges=result["pipe_edges"],
        air_edges=result["physical_edges"],
        kwh=result["kwh"]["base"],
        site_verified=False,
    )


def exposure(d, model, brief, p):
    data = read(d / "services.json")["wind"]
    sql = d / "energy/base/eplusout.sql"
    epw = d / "energy/base/climate.epw"
    require(
        sha(sql) == data["sql_sha256"]
        and sha(epw) == data["weather_sha256"] == brief["simulation"]["epw_sha256"],
        "energy basis",
    )
    require(
        not data["site_verified"] and data["missing_weather_hours"] == 0,
        "station scope",
    )
    with epw.open(encoding="latin1", newline="") as f:
        station = list(csv.reader(f))[8:]
    require(len(station) == 8760, "weather length")
    pdf = " ".join(
        " ".join(pg.extract_text().split())
        for pg in PdfReader(d / "Performance.pdf").pages
    )
    notes = [
        x.dxf.text
        for fn in sorted(d.glob("M-5*/reopened/source-export.dxf"))
        for x in ezdxf.readfile(fn).modelspace().query("TEXT")
    ]
    totals = []
    with closing(sqlite3.connect(sql.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for sel in p["choices"]:
            key = sel["key"]
            tag = "O" + key[1:]
            obs = data["units"][tag]
            sim = counts(db, station, key, model["mounts"][key][sel["mount"]]["along"])
            require(
                all(math.isclose(obs[k], n, abs_tol=1e-5) for k, n in sim.items()),
                "hourly totals " + tag,
            )
            heading = f"{sim['discharge_deg']:.1f}"
            note = f"{tag} / Outlet {heading} deg true / Opposing component >= 5 m/s / {sim['component_hours']} modelled h"
            require(
                sum(" ".join(s.split()) == note for s in notes) == 1, "AutoCAD " + tag
            )
            expected = [tag, sel["outdoor"], heading, *list(sim.values())[1:], 0]
            require(" ".join(map(str, expected)) in pdf, "report " + tag)
            totals.append(sim)
    return {k: sum(r[k] for r in totals) for k in totals[0] if k != "discharge_deg"}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sources", type=Path)
    p.add_argument("options", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    record = read(HERE / "evidence.json")
    rows = []
    for c in record["frozen"]["cases"]:
        option = args.options / c["case"]
        if (option / "issued/issue.json").is_file():
            rows.append(verify(args.sources / c["case"], option, c, record))
    require(bool(rows), "at least one reissue")
    with args.output.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(
            dict(issues=rows, release_credit=False), stream, indent=2, allow_nan=False
        )
        stream.write("\n")
