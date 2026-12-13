"""Two pairs of KIT development issues. Reconstruct design and compare hourly data without BSA."""

import json
import math
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from importlib.metadata import version
from pathlib import Path
import sys

import ezdxf
import numpy as np
from pythermalcomfort.models import pmv_ppd_iso
from pypdf import PdfReader

from check_controls import hourly, verify_sql
from check_panels import close, physical, replay
from check_program import read, require, sha, check_sql

MODES = ("base", "near_rating")
KEYS = ("Z001", "Z002", "Z003", "Z004")


def crossings(folder):
    dbpath = folder / "issued/energy/base/eplusout.sql"
    with closing(
        sqlite3.connect(dbpath.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        month, hour, t = hourly(db, "Z001", "Zone Mean Air Temperature")
        r = hourly(db, "Z001", "Zone Mean Radiant Temperature")[2]
        h = hourly(db, "Z001", "Zone Air Relative Humidity")[2]
    ans = pmv_ppd_iso(
        tdb=t,
        tr=r,
        vr=0.2,
        rh=h,
        met=1.1,
        clo=np.where((month >= 5) & (month <= 9), 0.6, 1.0),
        round_output=False,
        limit_inputs=True,
    )
    mask = (9 <= hour) & (hour <= 17)
    require(np.all(np.isfinite(ans.ppd[mask])), "occupied data")
    return mask & (abs(ans.pmv) <= 0.5) & (ans.ppd <= 10), ans.ppd


def controls(folder):
    plan = read(folder / "plan.json")["control_study"]
    require(plan["targets"] == ["Z002"], "independent target")
    options = []
    for i, temp in enumerate((23, 23.1, 23.2)):
        path = folder / "Control" / str(i)
        require(
            sha(path / "annual.json") == plan["attempts"][i]["annual_sha256"],
            "trial identity",
        )
        results = read(path / "annual.json")
        points = dict.fromkeys(KEYS, 23)
        points["Z002"] = temp
        runs = []
        for mode in MODES:
            require(
                "Timestep,60;" in (path / mode / "in.idf").read_text(),
                "time resolution",
            )
            runs.append(verify_sql(path, mode, results, points))
        options.append(runs)
    feasible = [
        i
        for i, pair in enumerate(options)
        if all(
            v["kwh"] <= base["kwh"] + 30
            and all(
                min(h) >= 2628
                and all(n >= o for n, o in zip(h, base["passed"][k], strict=True))
                for k, h in v["passed"].items()
            )
            for v, base in zip(pair, options[0], strict=True)
        )
    ]
    best = min(feasible, key=lambda i: options[i][0]["kwh"])
    require(
        plan["selected"] == best and len(plan["attempts"]) == len(options),
        "setpoint decision",
    )
    temp = (23, 23.1, 23.2)[best]
    points = dict.fromkeys(KEYS, 23)
    points["Z002"] = temp
    actual = read(folder / "energy/annual.json")
    for mode, expected in zip(MODES, options[best], strict=True):
        require(
            verify_sql(folder / "energy", mode, actual, points) == expected,
            "post-authoring replay",
        )
    return dict(
        selected_c=temp,
        initial=options[0],
        selected=options[best],
        kwh=[round(option[0]["kwh"], 4) for option in options],
    )


def office(folder, people, steps):
    d = folder / "issued"
    m = read(d / "inputs/building.json")
    info = read(d / "issue.json")
    model = read(d / "reopened.json")
    objects = physical(folder)
    service = read(d / "services.json")["rooms"]["Z003"]
    annual = read(d / "energy/annual.json")
    brief = read(folder / "brief.json")
    require("terminal_models" not in brief["split"], "default catalogue")
    for key, name in [
        ("Annual", "energy/annual.json"),
        ("Services", "services.json"),
        ("Brief", "inputs/brief.json"),
        ("Proposal", "plan.json"),
    ]:
        require(sha(d / name) == info["sha256"][key], name)
    counts = dict(zip(KEYS, [4, 1, people, 1], strict=True))
    rates = {
        k: 5 * counts[k] + 0.3 * area
        for k, area in zip(KEYS, [37.84, 11.44, 24.64, 11.44], strict=True)
    }
    for mode in ("base", "reference", "alternative", "near_rating"):
        db = d / "energy" / mode / "eplusout.sql"
        require(
            sha(db) == annual[mode]["sql_sha256"]
            and f"Timestep,{steps};" in (db.parent / "in.idf").read_text(),
            "annual binding",
        )
        fans = check_sql(db, rates, counts)
    notes = [
        "OFFICE",
        f"People {people} / OA {rates['Z003']:.2f} L/s / Existing balanced / Verify",
    ]
    require(model["survey"]["program"]["Z003"] == notes, "reopened room use")
    require(m["ifc_rooms"]["a132060"]["number"] == "201", "source room")
    zone = next(z for z in m["zones"] if z["id"] == "a132060")
    close(zone["facade_m"], 10)
    close(zone["glass_m2"], 6)
    mass = 1.2 * (rates["Z003"] / 1000 + 0.7 * 24.64 * 2.7 / 3600)
    ua = 0.55 * (27 - 6) + 1.6 * 6 + 1006 * mass
    sensible = ua * 9 + 11 * 24.64 + 86 * 6 + people * 70 + 0.2 * rates["Z003"]
    latent = mass * 10000 + 45 * people
    cooling = sensible + latent
    heat = ua * 30
    catalogue = [
        ("FDXM25F9", "RXM25R9", 2350, 1810, 3200, 145, 254, 9.525),
        ("FDXM35F9", "RXM35R9", 3320, 2260, 4000, 145, 254, 9.525),
        ("FDXM50F9", "RXM50R", 4890, 3330, 5800, 263, 355.6, 12.7),
    ]
    indoor, outdoor, _, _, _, q, mm, gas = next(
        t
        for t in catalogue
        if t[2] >= 1.1 * cooling
        and t[3] >= 1.1 * sensible
        and t[2] - t[3] >= 1.1 * latent
        and t[4] >= 1.1 * heat
    )
    require(
        objects["U003"]["selection"] == indoor + " / " + outdoor
        and service["outdoor"] == outdoor,
        "selected equipment",
    )
    for edge, peers in (
        ("BS", "US"),
        ("BR", "UR"),
        ("G", "UO"),
        ("L", "UO"),
        ("C", "UT"),
    ):
        r = objects[edge + "003"]
        require(
            len(r["ports"]) == 2
            and all(p["connected"] and len(p["owners"]) == 1 for p in r["ports"])
            and {p["owners"][0] for p in r["ports"]} == {a + "003" for a in peers},
            "connections " + edge,
        )
        if edge in ("BS", "BR"):
            require(
                abs(r["q"] - 3.6 * q) < 0.01 and abs(r["mm"] - mm) < 0.01,
                "native branch",
            )
        else:
            close(r["od_mm"], {"G": gas, "L": 6.35, "C": 26}[edge])
    for k in ("S003", "R003"):
        require(objects[k]["writable_flow"], "editable terminal")
        close(objects[k]["airflow"], 3.6 * q)
    drain = objects["C003"]
    fall = drain["start"][2] - drain["end"][2]
    close(fall, 0.02 * math.dist(drain["start"][:2], drain["end"][:2]))
    for key in ("L003", "G003"):
        e = objects[key]
        close(math.dist(e["start"], e["end"]), service["refrigerant"]["liquid_m"])
    summary = read(d / "M-001.json")["sheet"]
    a, b = summary["window"][:2]
    text = {}
    export = d / "M-001/reopened/source-export.dxf"
    require(
        sha(export) == read(d / "M-001/drawing-result.json")["native_export_sha256"],
        "AutoCAD export",
    )
    for e in ezdxf.readfile(export).modelspace().query("TEXT"):
        x, y = e.dxf.insert.vec2
        text[
            round((x - a) / summary["scale"], 2), round((y - b) / summary["scale"], 2)
        ] = e.dxf.text
    require(
        [text[x, 480] for x in (524, 549, 633, 660, 689, 737, 758)]
        == [
            "Z003",
            "201",
            str(round(cooling)),
            str(round(heat)),
            indoor,
            str(q),
            str(mm),
        ],
        "plan duty",
    )
    require(text[622, 380] == f"Z003  {people}p  {rates['Z003']:.2f}", "plan people")
    body = " ".join(
        " ".join(
            page.extract_text() for page in PdfReader(d / "Performance.pdf").pages
        ).split()
    )
    require(
        f"Z003 OFFICE {people} {70 * people} {45 * people} Sum {rates['Z003']:.2f} {rates['Z003']:.2f} {fans['Z003']:.2f}"
        in body
        and f"{round(sensible)} {round(latent)} {round(heat)} {q} {mm}" in body,
        "report duty",
    )
    return dict(
        people=people,
        cooling_w=cooling,
        heat_w=heat,
        indoor=indoor,
        outdoor=outdoor,
        air_lps=q,
        duct_mm=mm,
        outdoor_lps=rates["Z003"],
        gas_mm=gas,
        branch_m=service["refrigerant"]["liquid_m"],
        fall_mm=round(fall * 1000, 3),
        supply_xyz=objects["S003"]["xyz"],
        energy_kwh=annual["base"]["total_kwh"],
        checks=replay(folder, []),
    )


def compare(before, after, steps):
    old, new = physical(before), physical(after)
    require(set(old) == set(new) and len(new) == 40, "physical inventory")
    changes = sorted(k for k in new if old[k] != new[k])
    require(
        len(changes) == 10 and all(k.endswith("003") for k in changes),
        "unintended edits",
    )
    issue = read(after / "issued/issue.json")
    revision = read(after / "issued/revision.json")
    require(
        revision["previous_issue_sha256"] == sha(before / "issued/issue.json")
        and sha(after / "issued/revision.json") == issue["sha256"]["Revision"],
        "revision chain",
    )
    findings = issue["revision"]["findings"]
    require(findings == (["Z001 sensitivity"] if steps == 4 else []), "untouched room")
    left = office(before, 3, steps)
    right = office(after, 7, steps)
    x, u = crossings(before)
    y, v = crossings(after)
    changed = np.flatnonzero(x != y)
    require(
        [int(x.sum()), int(y.sum())] == ([3090, 3088] if steps == 4 else [3069, 3069]),
        "room 207",
    )
    if steps == 60:
        require(not len(changed), "retained hours")
        for folder, result in [(before, left), (after, right)]:
            result["control"] = controls(folder / "issued")
        for j in (0, 1):
            for k in ("Z001", "Z002", "Z004"):
                require(
                    left["control"]["selected"][j]["passed"][k]
                    == right["control"]["selected"][j]["passed"][k],
                    "retained room in both simulations",
                )
    crossings_207 = [
        dict(
            day=str(date(2025, 1, 1) + timedelta(days=int(i) // 24)),
            hour=1 + int(i) % 24,
            ppd_before=float(u[i]),
            ppd_after=float(v[i]),
        )
        for i in changed
    ]
    return dict(
        steps_per_hour=steps,
        previous=left,
        current=right,
        review=findings,
        changed=changes,
        unchanged=30,
        room207_crossings=crossings_207,
        annual_change_kwh=right["energy_kwh"] - left["energy_kwh"],
    )


def verify(coarse, coarse7, base, case):
    return dict(
        scope="Two KIT office development pairs. Compare within each pair. Cross-pair totals also reflect design and controls.",
        comfort_library=version("pythermalcomfort"),
        held=compare(coarse, coarse7, 4),
        refined=compare(base, case, 60),
    )


if __name__ == "__main__":
    print(json.dumps(verify(*map(Path, sys.argv[1:])), indent=2, allow_nan=False))
