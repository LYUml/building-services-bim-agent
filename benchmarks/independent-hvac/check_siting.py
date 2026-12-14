"""Audit a controlled split transfer, including the originally computed positions.

Use the private transfer and its separate digest, project IFC, original brief
and fresh read-only host capture. Does not invoke the BSA author or solver.
"""

import argparse
from contextlib import closing
import csv
import json
import math
from pathlib import Path
import runpy
import sqlite3

import ezdxf
from pypdf import PdfReader

from check_program import read, require, sha
import ports

TOOLS = Path(__file__).resolve().parents[1] / "operating"
counts = runpy.run_path(str(TOOLS / "verify_wind.py"))["counts"]
acoustics = runpy.run_path(str(TOOLS / "judge.py"))
MODES = ("base", "near_rating")


def machine(z, choice, stations, b, installed=None):
    station = stations[choice["mount"]]
    u, v = station["along"]
    cfg = b["split"]
    product = b["products"]["devices"][choice["indoor"]]
    require(product["outdoor"] == choice["outdoor"], "product match")
    offset = (
        choice.get("setback_m", cfg["back_from_inner_face_m"])
        + product["size_mm"][1] / 2000
    )
    x, y = station["anchor"]
    expected = (
        x + offset * v,
        y - offset * u,
        z["z"] + z["h"] - cfg["condenser_drop_m"],
    )
    if installed is not None:
        require(
            installed["comment"] == product["outdoor"]
            and math.dist(expected, installed["origin_m"]) < 0.0002,
            "outdoor installation " + z["key"],
        )
        connectors = installed["connectors"]
        require(
            len(connectors) == 2
            and all(
                c["physically_connected"] and math.dist(c["normal"], (-v, u, 0)) < 1e-5
                for c in connectors
            ),
            "outdoor rear ports " + z["key"],
        )
        nx, ny, _ = connectors[0]["normal"]
        u, v = ny, -nx
        expected = installed["origin_m"]
    return dict(axis=(u, v), xyz=expected, lwa=product["cooling_lwa"])


def noise(m, b, machines):
    windows = [e for e in m["elements"] if e["kind"] == "WINDOW"]
    cfg = b["split"]
    records = {}
    for w in windows:
        points = {}
        for key, unit in machines.items():
            r = unit["xyz"]
            if cfg.get("whole_window"):
                d = acoustics["prism_range"](w, r)
            else:
                import shapely as sh

                centre = sh.from_wkt(w["wkt"]).centroid
                d = math.dist((centre.x, centre.y, w["z"] + w["h"] / 2), r)
            require(d >= cfg["far_field_m"], "near-field " + w["id"])
            points[key] = unit["lwa"] - 11 + 10 * math.log10(cfg["directivity"] / d**2)
        records[w["id"]] = points
    require(len(windows) == len(records) > 0, "window survey")
    return acoustics["peak"](records), records


def hourly(folder, b, machines):
    answer = {}
    for mode in MODES:
        epw = folder / mode / "climate.epw"
        sql = folder / mode / "eplusout.sql"
        require(
            sha(epw) == b["simulation"]["epw_sha256"]
            and sha(sql) == read(folder / "annual.json")[mode]["sql_sha256"],
            "hourly evidence",
        )
        with epw.open(encoding="latin1", newline="") as f:
            station = list(csv.reader(f))[8:]
        require(len(station) == 8760, "weather year")
        with closing(
            sqlite3.connect(sql.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            answer[mode] = {
                k: counts(db, station, k, value["axis"])
                for k, value in machines.items()
            }
    return answer


def audit(ifc, brief, d, capture, token):
    manifest = d / "transmittal.json"
    require(sha(manifest) == token, "transfer token")
    files = read(manifest)["sha256"]
    require(
        set(files)
        == {
            p.relative_to(d).as_posix()
            for p in d.rglob("*")
            if p.is_file() and p != manifest
        },
        "transfer inventory",
    )
    for rel, h in files.items():
        p = (d / rel).resolve()
        require(p.is_relative_to(d.resolve()) and sha(p) == h, "transfer " + rel)
    info = read(d / "issue.json")
    m, b = read(d / "inputs/building.json"), read(d / "inputs/brief.json")
    require(
        sha(ifc) == info["sha256"]["IFC"] == m["ifc_sha256"]
        and sha(brief) == sha(d / "inputs/brief.json") == info["sha256"]["Brief"]
        and sha(d / "inputs/building.json") == info["sha256"]["Model"]
        and sha(d / "Performance.pdf") == info["report_sha256"],
        "design sources",
    )
    drawings = sorted(d.glob("M-*/Drawing.dwg"))
    physical = ports.verify(capture, d / "Air.rvt", drawings)
    require(physical["status"] == "pass", "unresolved host capture")
    items = {r["mark"]: r for r in read(capture / "services.json")["elements"]}
    final = read(d / "plan.json")
    control = final["control_study"]
    study = control["siting"]
    require(
        not study["site_verified"] and not info["construction_approved"],
        "unverified field evidence",
    )
    original = read(d / "Control/original.json")
    require(
        sha(d / "Control/original.json") == control["original_sha256"]
        and original["input_sha256"]
        == final["input_sha256"]
        == [info["sha256"]["Model"], sha(brief)],
        "original proposal",
    )
    rooms = {z["key"]: z for z in m["zones"]}
    require(set(study["rooms"]) == set(rooms), "room coverage")
    choices = [{r["key"]: r for r in p["choices"]} for p in (original, final)]
    require(
        all(
            len(p["choices"]) == len(rooms) and set(c) == set(rooms)
            for p, c in zip((original, final), choices, strict=True)
        ),
        "choice coverage",
    )

    def installed(i):
        return {
            k: machine(
                z, choices[i][k], m["mounts"][k], b, items["O" + k[1:]] if i else None
            )
            for k, z in rooms.items()
        }

    first, last = installed(0), installed(1)
    low, _ = noise(m, b, first)
    high, windows = noise(m, b, last)
    require(
        high <= min(low, b["split"]["window_dba"]) + 1e-6
        and abs(low - study["worst_dba"]) < 1e-5
        and abs(high - study["selected_dba"]) < 1e-5,
        "combined sound",
    )
    saved = next(iter(read(d / "services.json")["noise"].values()))["receivers"]
    require(
        len(saved) == len(windows) and {x["id"] for x in saved} == set(windows),
        "receiver coverage",
    )
    for w in saved:
        for k, value in windows[w["id"]].items():
            require(
                abs(w["sources_dba"]["O" + k[1:]] - value) < 1e-5,
                "window contribution " + w["id"],
            )
    before = hourly(d / "Control" / str(control["selected"]), b, first)
    after = hourly(d / "energy", b, last)
    report = " ".join(
        " ".join(page.extract_text().split())
        for page in PdfReader(d / "Performance.pdf").pages
    )
    exports = [
        (capture / r["export"]).resolve()
        for r in read(capture / "reopen.json")["sheets"]
    ]
    require(
        all(path.is_relative_to(capture.resolve()) for path in exports),
        "capture location",
    )
    notes = [
        " ".join(t.dxf.text.split())
        for path in exports
        for t in ezdxf.readfile(path).modelspace().query("TEXT")
    ]
    moved = []
    delta = {}
    for key in rooms:
        a, c = [dict(options[key]) for options in choices]
        change = a != c
        if change:
            moved.append(key)
        entry = study["rooms"][key]
        require(
            change == entry["moved"] and not (change and entry["fixed"]),
            "reported work " + key,
        )
        for opt in (a, c):
            for field in ("mount", "sense"):
                opt.pop(field)
        require(a == c, "equipment or duty changed " + key)
        hours = []
        for mode in MODES:
            old, new = before[mode][key], after[mode][key]
            for field in (
                "component_hours",
                "heating_hours",
                "cooling_hours",
                "opposing_hours",
            ):
                require(
                    old[field] == entry["original"][mode][field]
                    and new[field] == entry["selected"][mode][field]
                    and new[field] <= old[field],
                    "wind " + mode + " " + field + " " + key,
                )
            hours.extend([old["component_hours"], new["component_hours"]])
        require((hours[1] < hours[0]) == change, "primary improvement " + key)
        tag = "O" + key[1:]
        heading = f"{after['base'][key]['discharge_deg'] % 360:.1f}"
        note = f"{tag} / Outlet {heading} deg true / Opposing component >= 5 m/s / {hours[1]} modelled h"
        require(notes.count(note) == 1, "AutoCAD " + tag)
        initial = f"{before['base'][key]['discharge_deg'] % 360:.1f}"
        action = "Fixed" if entry["fixed"] else "Moved" if change else "Kept"
        row = " ".join(
            [
                key,
                action,
                str(entry["alternatives"]),
                initial,
                heading,
                *map(str, hours),
            ]
        )
        require(report.count(row) == 1, "report " + tag)
        delta[key] = hours
    totals = {
        mode: [
            sum(v["component_hours"] for v in obs[mode].values())
            for obs in (before, after)
        ]
        for mode in MODES
    }
    require(
        info["outdoor_siting"]["moved"] == sorted(moved)
        and info["outdoor_siting"]["component_unit_hours"] == totals,
        "delivery totals",
    )
    require(
        report.count(f"Original {low:.2f} / Selected {high:.2f}")
        == math.ceil(len(rooms) / 12),
        "noise table",
    )
    return dict(
        moved=sorted(moved),
        units=delta,
        unit_hours=totals,
        peak_window_dba=[low, high],
        receivers=len(windows),
        field_verified=False,
        ports=physical["ports"],
        paths=len(physical["paths"]),
        sheets=len(drawings),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("ifc", "brief", "transfer", "capture"):
        cli.add_argument(name, type=Path)
    cli.add_argument("token")
    args = cli.parse_args()
    print(
        json.dumps(
            audit(args.ifc, args.brief, args.transfer, args.capture, args.token),
            indent=2,
            allow_nan=False,
        )
    )
