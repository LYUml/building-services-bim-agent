"""Read-only development check of direct room ventilation after licensed reopening."""

from contextlib import closing
from pathlib import Path
import argparse
import json
import math
import sqlite3

import ezdxf
import networkx as nx
import shapely as sh
from pypdf import PdfReader

from check_pressure import physical, reference
from check_program import read, require, sha


def curve(points, q):
    for (a, x), (b, y) in zip(points, points[1:]):
        if a <= q <= b:
            return x + (q - a) * (y - x) / (b - a)
    raise ValueError("Outside fan table")


def hours(db, zones, calendar):
    electricity = 0
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        for key, (lps, watts) in zones.items():
            for name, rate in (
                ("Zone Ventilation Standard Density Volume Flow Rate", lps / 1000),
                ("Zone Ventilation Fan Electricity Energy", 2 * watts * 3600),
            ):
                values = conn.execute(
                    """SELECT t.Hour,r.Value FROM ReportData r
                    JOIN Time t USING(TimeIndex)
                    JOIN ReportDataDictionary d USING(ReportDataDictionaryIndex)
                    WHERE d.ReportingFrequency='Hourly' AND d.KeyValue=? AND d.Name=?
                    ORDER BY t.TimeIndex""",
                    (key, name),
                ).fetchall()
                require(
                    len(values) == 8760
                    and all(
                        abs(v - (rate if h in calendar else 0)) < 1e-4
                        for h, v in values
                    ),
                    key + " " + name,
                )
                if "Energy" in name:
                    electricity += math.fsum(v for h, v in values) / 3.6e6
    return electricity


def supplies(root):
    config = read(root / "inputs/brief.json")
    model = read(root / "inputs/building.json")
    targets = config["room_program"]
    schedules = {}
    for z in model["zones"]:
        use = targets["rooms"].get(z["id"], {})
        profile = targets["uses"][use.get("use", z["kind"])]
        area = sh.from_wkt(z["wkt"]).area
        people = use.get("people", math.ceil(area / profile["m2_person"]))
        terms = profile["outdoor"]
        require(
            terms["method"] == "Sum", "Only the additive study duty is covered here"
        )
        q = (
            people * terms["lps_person"]
            + area * terms["lps_m2"]
            + terms["fixed_lps"]
            + terms["ach"] * area * z["h"] / 3.6
        )
        schedules[z["key"]] = (q, terms)
    return schedules


def ducts(air, parts, q, tag, hood):
    drop = 0
    mm = parts["B" + tag]["diameter_mm"]
    for key, role in (("B" + tag, "runout"), ("D" + hood, "weather")):
        d = parts[key]
        length = math.dist(*[v["origin_m"] for v in d["connectors"]])
        require(
            abs(d["length_m"] - length) < 0.0001 and abs(d["diameter_mm"] - mm) < 0.01,
            "physical bore and length " + key,
        )
        require(
            abs(d["flow_m3h"] - 3.6 * q) < 0.01
            and abs(d["displayed_flow"]["m3h"] - 3.6 * q) < 0.01,
            "duct volume " + key,
        )
        speed, gradient, exit_pa = reference["loss"](
            air, d["flow_m3h"], d["diameter_mm"]
        )
        require(
            speed <= air["velocity_ms"][role] and gradient <= air["max_pa_m"],
            "sizing " + key,
        )
        drop += length * gradient + exit_pa
    return drop, mm


def verify(root):
    root = Path(root)
    info = read(root / "issue.json")
    require(sha(root / "Performance.pdf") == info["report_sha256"], "Changed report")
    for key, name in (
        ("Brief", "inputs/brief.json"),
        ("Model", "inputs/building.json"),
        ("Revit", "Air.rvt"),
        ("Annual", "energy/annual.json"),
        ("Readback", "reopened.json"),
        ("Services", "services.json"),
    ):
        require(sha(root / name) == info["sha256"][key], "Changed " + name)
    b = read(root / "inputs/brief.json")
    schedules = supplies(root)
    air = dict(b["split"]["balanced_ventilation"], rho=b["loads"]["rho"])
    cfg = air["system"]
    reopened = read(root / "reopened.json")
    items = reopened["items"]
    actual = read(root / "services.json")["balanced_ventilation"]["circuits"]
    parts = {
        p["mark"]: p for p in read(root / "NativeReview/services.json")["elements"]
    }
    paths = {
        p["terminal"]["mark"]: p
        for p in read(root / "NativeReview/physical-paths.json")["paths"]
    }
    text = " ".join(
        " ".join(
            p.extract_text() for p in PdfReader(root / "Performance.pdf").pages
        ).split()
    )
    fans = {f["id"]: f for f in cfg["fans"]}
    drawings = {}
    for sheet in info["sheets"]:
        tag = sheet["sheet"]
        if tag.startswith("M-3"):
            require(
                sha(root / tag / "Drawing.dwg") == info["sha256"][tag],
                "Changed ventilation DWG",
            )
            drawings[tag] = ezdxf.readfile(
                root / tag / "reopened/source-export.dxf"
            ).modelspace()
    duty = {}
    margins = []
    tags = set()
    for k, (q, terms) in schedules.items():
        pressure = terms["fan_pa"]
        duty[k] = (q, q / 1000 * pressure / terms["fan_efficiency"])
        for mode in ("S", "X"):
            t = "V" + mode + k[1:]
            tags.add(t)
            fan = "F" + t
            hood = ("OA" if mode == "S" else "EA") + t
            route = [hood, "D" + hood, fan, "B" + t, t]
            if mode == "X":
                route.reverse()
            graph = physical({id: items[id] for id in route})
            require(
                nx.shortest_path(graph, route[0], route[-1]) == route,
                "physical path " + t,
            )
            require(
                paths[t]["equipment"]["mark"] == fan
                and abs(parts[t]["displayed_flow"]["m3h"] - q * 3.6) < 0.01,
                "terminal duty " + t,
            )
            loss, mm = ducts(air, parts, q, t, hood)
            loss += sum(cfg[f] for f in ("filter_pa", "grille_pa", "hood_pa"))
            balance = pressure - loss
            loaded = (
                pressure
                + air["filter_loading"]["added_pa"]["S" if mode == "S" else "E"]
            )
            unit = fans[items[fan]["selection"]]
            limit = curve(unit["curve"], q / 1000)
            spare = limit - loaded - air["fan_reserve_pa"]
            require(
                min(balance, spare) >= 0
                and unit["efficiency"] == terms["fan_efficiency"],
                "fan duty " + t,
            )
            margins.append(spare)
            expected = (
                loss,
                balance,
                pressure,
                loaded,
                limit,
                air["fan_reserve_pa"],
                spare,
            )
            declared = actual[t]["duty"]
            for name, value in zip(
                (
                    "path_pa",
                    "balance_pa",
                    "required_pa",
                    "loaded_pa",
                    "available_pa",
                    "reserve_pa",
                    "margin_pa",
                ),
                expected,
                strict=True,
            ):
                require(
                    abs(declared[name] - value) < 0.002, "pressure " + name + " " + t
                )
            row = " ".join(
                [k, t, fan, hood, f"{q:.2f}", *[f"{n:.2f}" for n in expected]]
            )
            require(text.count(row) == 1, "report duty " + t)
            width = mm / 1000 + 2 * air["opening_margin_m"]
            cuts = reopened["survey"]["air_openings"]["B" + t]
            require(
                len(cuts) == 11
                and cuts[3] > 0
                and math.dist(cuts, [width, width, 0, *([cuts[3]] * 4), 0, 0, 0, 0])
                < 0.0002,
                "physical opening " + t,
            )
            rows = []
            for space in drawings.values():
                content = [
                    e.dxf for e in space.query("TEXT") if e.dxf.layer == "H-NOTE"
                ]
                for entity in content:
                    if entity.text == t:
                        cols = [
                            v.text
                            for v in sorted(content, key=lambda o: o.insert.x)
                            if abs(v.insert.y - entity.insert.y) < 0.01
                        ]
                        if len(cols) == 17:
                            rows.append(cols)
            require(len(rows) == 1, "DWG inventory " + t)
            line = rows[0]
            require(
                line[:5] == [t, k, fan, unit["id"], hood]
                and abs(float(line[12]) - 1000 * width) < 0.01
                and abs(float(line[-1]) - 1000 * cuts[3]) < 0.01,
                "DWG opening " + t,
            )
            for value, target in zip(
                line[5:11], (q * 3.6, mm, balance, pressure, loaded, spare), strict=True
            ):
                require(abs(float(value) - target) < 0.006, "DWG pressure or flow " + t)
    require(
        tags == actual.keys() == {k for k in paths if k.startswith(("VS", "VX"))},
        "extra ventilation services",
    )
    sql = root / "energy/base/eplusout.sql"
    require(
        sha(sql) == read(root / "energy/annual.json")["base"]["sql_sha256"],
        "annual output",
    )
    electricity = hours(sql, duty, b["simulation"]["operating_hours"])
    require(
        abs(electricity - info["balanced_ventilation"]["ventilation_kwh"]) < 0.005,
        "ventilation fan meter",
    )
    return dict(
        paths=len(tags),
        wall_probes=11 * len(tags),
        minimum_spare_pa=min(margins),
        outdoor_lps=sum(q for q, w in duty.values()),
        fan_kwh=electricity,
    )


def inventory(root):
    elements = read(root / "NativeReview/services.json")["elements"]
    result = {}
    for part in elements:
        mark = part["mark"]
        require(
            mark and mark not in result and not part["pinned"], "equipment identity"
        )
        ports = sorted(
            (p["origin_m"], p["normal"], p["diameter_mm"], p["direction"])
            for p in part["connectors"]
        )
        require(
            ports and all(p["physically_connected"] for p in part["connectors"]),
            "open port " + mark,
        )
        result[mark] = (
            {
                k: part.get(k)
                for k in (
                    "origin_m",
                    "axis_m",
                    "diameter_mm",
                    "comment",
                    "family",
                    "type_name",
                    "category",
                )
            },
            ports,
            part.get("displayed_flow"),
        )
    return result


def retained(before, after):
    """Controlled occupancy revision with all plant and duct geometry retained."""
    prior = verify(before)
    current = verify(after)
    first, last = supplies(before), supplies(after)
    require(first.keys() == last.keys(), "room inventory")
    original, new = inventory(before), inventory(after)
    require(original.keys() == new.keys(), "changed physical inventory")
    expected = {}
    changed = []
    for key, (q, _) in first.items():
        target = last[key][0]
        if abs(q - target) < 1e-6:
            continue
        for prefix, end in (("VS", "OA"), ("VX", "EA")):
            tag = prefix + key[1:]
            changed.append(tag)
            for k in (tag, "B" + tag, "D" + end + tag):
                expected[k] = (target - q) * 3.6
    require(changed, "no change in scheduled outdoor air")
    for k, part in original.items():
        require(part[:2] == new[k][:2], "changed installation " + k)
        old, updated = part[2], new[k][2]
        if k in expected:
            require(
                abs(updated["m3h"] - old["m3h"] - expected[k]) < 0.01
                and old["text"] != updated["text"],
                "displayed change " + k,
            )
        else:
            require(old == updated, "unrelated schedule changed " + k)
    info = read(after / "issue.json")
    require(
        sha(after / "revision.json") == info["sha256"]["Revision"], "changed revision"
    )
    receipt = info["revision"]
    require(
        sha(before / "issue.json") == receipt["previous_issue_sha256"],
        "wrong first issue",
    )
    edits = receipt["ventilation_changed"]
    require(
        edits["flow"] == sorted(changed)
        and not any(edits[k] for k in ("layout", "added", "removed", "fan")),
        "wrong change list",
    )
    return dict(
        retained_parts=len(new),
        changed_flow_cells=sorted(expected),
        before=prior,
        after=current,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--retained-from", type=Path)
    args = parser.parse_args()
    result = (
        retained(args.retained_from, args.package)
        if args.retained_from
        else verify(args.package)
    )
    print(json.dumps(result, indent=2))
