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


def routes(root, brief, schedules):
    """Debit each wet duty against its own donor before checking physical fan paths."""
    model = read(root / "inputs/building.json")
    policy = brief["split"].get("sanitary_exhaust")
    result = {}
    rooms = model.get("sanitary", {}).get("pairs", {})
    require(bool(policy) == bool(rooms), "Missing or unexpected sanitary duty")
    for zone, (gross, terms) in schedules.items():
        direct = gross
        extra = {}
        for guid, r in rooms.items():
            if r["zone"] == zone:
                qty = len(r["fixtures"])
                flow = (
                    qty * policy["per_fixture_lps"]
                    if qty
                    else policy["per_compartment_lps"]
                )
                require(
                    flow > 0
                    and r["terminal"] not in extra
                    and r["terminal"].startswith("WX"),
                    "WC demand",
                )
                extra[r["terminal"]] = flow
                direct -= flow
        require(
            direct > 0 and (not extra or direct >= policy["minimum_direct_lps"] - 1e-7),
            "donor " + zone,
        )
        result[zone] = {"VS" + zone[1:]: gross, "VX" + zone[1:]: direct, **extra}
    require(
        sum(map(len, result.values())) == 2 * len(schedules) + len(rooms),
        "unassigned WC duty",
    )
    return result


def setout(root, parts, brief, schedules, paths, summary, text):
    """Rebuild sound power, receiver distances and pressure reserve from native marks."""
    project = brief["split"]
    air = project["balanced_ventilation"]
    delta = air["hood_tolerance_m"]
    require(delta > 0 and math.isfinite(delta), "invalid hood travel")
    sources = {}
    fans = {q["id"]: q for q in air["system"]["fans"]}
    equipment = brief["products"]["devices"]
    units = []
    intake = []
    exhaust = []
    spare = []
    for k, item in parts.items():
        if k.startswith("O") and k[1:].isdigit():
            source = equipment[parts["U" + k[1:]]["comment"].split(" / ")[0]]
            require(source["outdoor"] == item["comment"], "condenser type")
            sources[k] = (source["cooling_lwa"], 0)
            units.append(item["origin_m"][:2])
    for group_tags in routes(root, brief, schedules).values():
        for tag in group_tags:
            side, group = ("OA", intake) if tag.startswith("VS") else ("EA", exhaust)
            fan = "F" + tag
            hood = side + tag
            group.append(parts[hood]["origin_m"][:2])
            catalog = fans[parts[fan]["comment"]]
            sources[fan] = (catalog["casing_lwa"], 0)
            sources[hood] = (catalog["hood_lwa"], delta)
            spool = parts["D" + hood]
            require(spool["length_m"] - delta >= 0.15 - 1e-8, "spool too short " + tag)
            _, gradient, _ = reference["loss"](
                dict(air, rho=brief["loads"]["rho"]),
                spool["flow_m3h"],
                spool["diameter_mm"],
            )
            remaining = paths[tag]["duty"]["balance_pa"] - delta * gradient
            require(remaining >= 0, "spool pressure loss " + tag)
            spare.append(remaining)

    def closest(first, last):
        return min(math.dist(p, u) for p in first for u in last)

    hoods = closest(intake, exhaust) - 2 * delta
    outdoor = closest(intake, units) - delta
    require(
        hoods >= air["minimum_weather_spacing_m"]
        and outdoor >= air["minimum_discharge_spacing_m"],
        "hood separation",
    )
    windows = [
        e
        for e in read(root / "inputs/building.json")["elements"]
        if e["kind"] == "WINDOW"
    ]
    nearest = math.inf
    levels = {}
    for window in windows:
        poly = sh.from_wkt(window["wkt"])
        z = window["z"]
        power = 0
        for tag, (lwa, shift) in sources.items():
            x, y, h = parts[tag]["origin_m"]
            distance = (
                math.hypot(
                    poly.distance(sh.Point(x, y)), max(z - h, 0, h - z - window["h"])
                )
                - shift
            )
            nearest = min(distance, nearest)
            require(
                distance >= project["far_field_m"] - 1e-8, "near-field under travel"
            )
            power += 10 ** ((lwa - 11) / 10) * project["directivity"] / distance**2
        levels[window["id"]] = 10 * math.log10(power)
    worst = max(levels, key=levels.get)
    require(
        levels[worst] <= project["window_dba"] and summary["critical"] == worst,
        "window bound",
    )
    for key, expected in dict(
        travel_m=delta,
        hood_spacing_m=hoods,
        discharge_spacing_m=outdoor,
        least_balance_pa=min(spare),
        peak_dba=levels[worst],
        nearest_m=nearest,
    ).items():
        require(abs(expected - summary[key]) < 1e-5, "set-out " + key)
    for message in (
        f"{1000 * delta:g} mm along each exterior duct",
        f"{hoods:.3f} m min",
        f"{outdoor:.3f} m min",
        f"{levels[worst]:.2f} dBA max",
        f"Least trim left {min(spare):.2f} Pa",
    ):
        require(message in text, "missing set-out value " + message)
    return dict(
        sources=len(sources),
        windows=len(windows),
        hood_min_m=hoods,
        unit_min_m=outdoor,
        peak_dba=levels[worst],
        least_trim_pa=min(spare),
    )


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
            require(
                sha(root / tag / "reopened/source-export.dxf")
                == read(root / tag / "drawing-result.json")["native_export_sha256"],
                "Changed ventilation export",
            )
            drawings[tag] = ezdxf.readfile(
                root / tag / "reopened/source-export.dxf"
            ).modelspace()
    duty = {}
    margins = []
    tags = set()
    groups = routes(root, b, schedules)
    pressure_study = b.get("control_study", {}).get("ventilation_pressure")
    reset = {}
    if pressure_study:
        require(sha(root / "plan.json") == info["sha256"]["Proposal"], "Proposal")
        evidence = read(root / "plan.json")["control_study"]["ventilation_pressure"]
        require(evidence["policy"] == pressure_study, "Pressure policy")
        reset = evidence["selected_pa"]
        require(reset.keys() <= schedules.keys(), "Pressure zones")
    for k, (gross, terms) in schedules.items():
        pressure = reset.get(k, terms["fan_pa"])
        costs = {}
        duty[k] = (gross, gross / 1000 * pressure / terms["fan_efficiency"])
        for t, q in groups[k].items():
            mode = t[1]
            require(t not in tags and q > 0, "duplicate or unserved branch")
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
            transfer = (
                b["split"]["sanitary_exhaust"]["transfer_pa"]
                if t.startswith("WX")
                else 0
            )
            loss += transfer
            weather = parts["D" + hood]
            gradient = reference["loss"](
                air, weather["flow_m3h"], weather["diameter_mm"]
            )[1]
            costs[t] = loss + gradient * air.get("hood_tolerance_m", 0)
            require(
                abs(actual[t]["duty"]["transfer_pa"] - transfer) < 1e-7,
                "double or missing transfer loss",
            )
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
        if pressure_study:
            option = evidence["options"][k]
            index = max(costs, key=costs.get)
            path = costs[index]
            require(
                option["index"] == index
                and abs(option["path_pa"] - path) < 0.002
                and option["initial_pa"] == terms["fan_pa"],
                "Critical fan path " + k,
            )
            step = pressure_study["step_pa"]
            needed = max(pressure_study["minimum_pa"], path + pressure_study["trim_pa"])
            if k in reset:
                require(
                    needed - 0.002 <= pressure < needed + step + 0.002
                    and pressure < terms["fan_pa"]
                    and abs(pressure / step - round(pressure / step)) < 1e-6,
                    "Fan target " + k,
                )
                require(
                    "OA " + f"{pressure:g}" + " Pa" in reopened["survey"]["control"][k],
                    "Reopened RVT pressure " + k,
                )
            require(
                all(actual[t]["entry"]["fan_pa"] == pressure for t in costs),
                "Unequal donor fan pressure " + k,
            )
    require(
        tags == actual.keys() == {k for k in paths if k.startswith(("VS", "VX", "WX"))},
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
    allowance = {}
    if "hood_tolerance_m" in air:
        allowance["setout"] = setout(
            root,
            parts,
            b,
            schedules,
            actual,
            info["balanced_ventilation"]["hood_allowance"],
            text,
        )
    return dict(
        **allowance,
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
