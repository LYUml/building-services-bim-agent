"""Read a development balance sheet from separate host captures without author imports."""

from collections import Counter
from itertools import groupby
import math

import ezdxf
from check_program import read, require, sha


def demand(capture, separate=frozenset()):
    """Count panels by physical supply paths at each handler."""
    paths = read(capture / "physical-paths.json")["paths"]
    counts = Counter(
        r["equipment"]["mark"]
        for r in paths
        if r["service"] == "SupplyAir"
        and (not separate or r["terminal"]["mark"] not in separate)
    )
    require(bool(counts), "no supply paths in capture")
    return {
        f"M-{201 + i // 2}"
        for i in range(sum(math.ceil(n / 7) for n in counts.values()))
    }


def tap(route, objects):
    chain = [key for key, _ in groupby(step["mark"] for step in route["steps"])]
    require(
        chain[0] == route["terminal"]["mark"]
        and chain[-1] == route["equipment"]["mark"],
        "terminal endpoints",
    )
    fittings = [i for i, k in enumerate(chain) if objects[k]["role"] == "DuctFitting"]
    require(bool(fittings), "missing main takeoff")
    main = chain[fittings[0] + 1]
    require(
        all(objects[k]["role"] == "DuctCurves" for k in [main, chain[1]]),
        "branch ducts",
    )
    heaters = {k for k in chain if objects[k]["role"] == "DuctAccessory"}
    return main, chain[1], heaters, len(fittings)


def diagram(exports, labels, hashes):
    by_label = {}
    for label in sorted(labels):
        records = {}
        for entry in ezdxf.readfile(exports[hashes[label]]).modelspace().query("TEXT"):
            if entry.dxf.layer != "H-NOTE":
                continue
            point = (round(entry.dxf.insert.x, 2), round(entry.dxf.insert.y, 2))
            require(point not in records, "overlapping schematic text")
            records[point] = " ".join(entry.dxf.text.split())
        by_label[label] = records
    return by_label


def traverse(points, bounds, key):
    """Test the development IFC's rectangular office bounds, independently of the plan."""
    horizontal = Counter(tuple(p["xyz_m"][:2]) for p in points)
    require(
        len(points) == 12
        and len({tuple(p["xyz_m"]) for p in points}) == 12
        and len(horizontal) == 4
        and set(horizontal.values()) == {3}
        and Counter(p["xyz_m"][2] for p in points) == {0.1: 4, 0.6: 4, 1.1: 4}
        and all(
            min(x - lo, hi - x) >= 0.6 - 0.0001
            for station in horizontal
            for x, (lo, hi) in zip(station, bounds[:2], strict=True)
        )
        and all(p["speed_ms"] is None and p["temperature_c"] is None for p in points),
        "sample locations " + key,
    )


def losses(air):
    policy = air["filter_loading"]
    values = policy["added_pa"]
    require(
        policy["control"] == "constant_volume"
        and values.keys() == {"S", "E"}
        and all(
            type(v) in (int, float) and math.isfinite(v) and v >= 0
            for v in values.values()
        )
        and air["fan_eff"] == 0.62
        and air["fan_reserve_pa"] == 30,
        "KIT filter study conditions",
    )
    return values


def filter_duty(bank, side, terms, pa, before, allowed, text, air):
    """Reconcile both fan states with the project filter increments."""
    both = losses(air)
    load = both[side]
    perf = bank["performance"]
    test = perf["loaded"]
    row = test["sides"][side]
    name = "AH" + bank["tag"] + "/" + side
    q = sum(terms[k]["airflow"] for k in pa) / 3600
    critical = max(pa.values())
    old = allowed - max(before.values()) - load
    margin = allowed - critical - load
    index = row["critical"]
    first = bank["revision"]["initial_loaded_margin_pa"][side]
    i = int(side == "E")
    w = 1000 * test["plant"]["fan_electric_kw"][i]
    power = 1000 * perf["plant"]["fan_electric_kw"][i]
    require(
        test["field_verified"] is False
        and test["reserve_pa"] == 30
        and test["control"] == "constant_volume"
        and row["added_pa"] == load
        and margin >= 0
        and abs(row["margin_pa"] - margin) < 0.001
        and abs(first - old) < 0.001
        and abs(test["plant"]["static_pa"][i] - critical - load) < 0.001
        and abs(row["required_pa"] - critical - load) < 0.001
        and abs(pa[index] - critical) < 0.001
        and abs(power - critical * q / 0.62) < 0.01
        and abs(w - (critical + load) * q / 0.62) < 0.01
        and abs(test["added_fan_w"] - sum(both.values()) * q / 0.62) < 0.01,
        "loaded filter duty " + name,
    )
    require(
        row["terminal_lps"].keys() == row["path_pa"].keys() == pa.keys()
        and all(
            abs(row["path_pa"][k] - p - load) < 0.001
            and abs(row["terminal_lps"][k] - terms[k]["airflow"] / 3.6) < 0.001
            for k, p in pa.items()
        ),
        "loaded branch readings " + name,
    )
    fields = [
        name,
        index,
        "%.1f" % (perf["sides"][side]["q_m3h"] / 3.6),
        "%.2f" % perf["sides"][side]["required_pa"],
        "%.2f" % load,
        "%.2f" % row["required_pa"],
        "%.2f" % perf["limits_pa"][side],
        "%.2f" % first,
        "%.2f" % row["margin_pa"],
        "%.1f" % power,
        "%.1f" % w,
        str(len(pa)),
    ]
    require(" ".join(fields) in " ".join(text.split()), "filter report " + name)
    return margin


def audit(root, capture, exports, text, sources, *, separate=frozenset()):
    issue = read(root / "issue.json")
    hashes = issue["sha256"]
    task = root / "inputs/brief.json"
    require(sha(task) == hashes["Brief"], "filter brief")
    brief = read(task)
    air = brief.get("shared_alternative", brief)["shared_air"]
    increments = losses(air) if "filter_loading" in air else {}
    template = root / "air-test.json"
    require(sha(template) == hashes["AirTest"], "test plan identity")
    plan = read(template)
    components = read(capture / "services.json")["elements"]
    parts = {v["mark"]: v for v in components}
    primary = read(root / "reopened.json")["items"]
    for k, r in primary.items():
        if r["category"] == "Ducts":
            other = parts[k]
            require(
                abs(other["length_m"] - r["m"]) < 0.0001
                and abs(other["diameter_mm"] - r["mm"]) < 0.001
                and abs(other["flow_m3h"] - r["q"]) < 0.01,
                "captured duct " + k,
            )
    paths = read(capture / "physical-paths.json")["paths"]
    sheets = diagram(exports, demand(capture, separate), hashes)
    terms = {}
    require(
        plan["measured"] is False
        and plan["basis"]
        == {k: hashes[k] for k in ("Model", "Brief", "Revit", "Readback", "Duties")},
        "measurement basis",
    )
    require(
        Counter(r["id"] for r in plan["rooms"].values())
        == Counter(r["id"] for r in sources.values()),
        "missing or repeated survey room",
    )
    for key, room in plan["rooms"].items():
        src = sources[room["number"]]
        require(
            src["id"] == room["id"]
            and abs(src["outdoor_lps"] - room["required_outdoor_lps"]) < 0.001,
            "measurement room " + key,
        )
        traverse(room["traverse"], src["bounds"], key)
    for ah, unit in plan["units"].items():
        require(unit["uid"] == parts[ah]["unique_id"], "unit station " + ah)
        for s, row in unit["sides"].items():
            hood = row["weather"]
            require(
                hood["uid"] == parts[hood["mark"]]["unique_id"], "weather station " + ah
            )
            for mark, m in row["terminals"].items():
                require(mark not in terms, "duplicate terminal station")
                terms[mark] = (ah, s, m)
    require(
        set(terms) | separate == {t["terminal"]["mark"] for t in paths}
        and len(terms) + len(separate) == len(paths)
        and set(plan.get("separate_exhaust", {})) == separate,
        "terminal mapping",
    )
    for route in paths:
        k = route["terminal"]["mark"]
        if k in separate:
            continue
        ah, side, m = terms[k]
        obj = parts[k]
        zone = m["zone"]
        room = plan["rooms"][zone]
        require(
            ah == route["equipment"]["mark"] == room["unit"]
            and side == {"SupplyAir": "S", "ReturnAir": "E"}[route["service"]],
            "branch endpoint " + k,
        )
        require(
            m["uid"] == obj["unique_id"]
            and math.dist(obj["origin_m"], m["xyz_m"]) < 0.0001
            and all(
                lo < x < hi
                for x, (lo, hi) in zip(
                    obj["origin_m"][:2],
                    sources[room["number"]]["bounds"][:2],
                    strict=True,
                )
            )
            and abs(route["duty_m3h"] / 3.6 - m["target_lps"]) < 0.001
            and m["flow_lps"] is None,
            "terminal identity and flow " + k,
        )
        main, branch, heaters, rank = tap(route, parts)
        require(
            m["main"] == main
            and m["branch"] == branch
            and abs(m["main_lps"] * 3.6 - parts[main]["flow_m3h"]) < 0.01
            and abs(m["main_mm"] - parts[main]["diameter_mm"]) < 0.01
            and abs(m["branch_mm"] - parts[branch]["diameter_mm"]) < 0.01
            and set(m["heaters"]) == heaters
            and all(parts[h]["unique_id"] == m["heaters"][h]["uid"] for h in heaters),
            "physical branch chain " + k,
        )
        hits = [
            (s, x, y)
            for s, vals in sheets.items()
            for (x, y), value in vals.items()
            if value == k
        ]
        require(len(hits) == 1, "one schematic terminal " + k)
        label, x, y = hits[0]
        row = sheets[label]
        supply = side == "S"
        cy = y - (21 if supply else -13)
        trunk = parts[main]
        require(
            x == 194 + 91 * ((rank - 1) % 7)
            and row[89, cy - 2] == ah
            and row[x + 30, y] == "Rm " + room["number"],
            "branch order " + k,
        )
        fan = plan["units"][ah]["sides"][side]
        require(
            ("loaded_pa" in fan) == bool(increments),
            "missing or unexpected loaded pressure " + k,
        )
        if "loaded_pa" in fan:
            require(
                fan["filter_pa"] == increments[side]
                and abs(fan["loaded_pa"] - fan["required_pa"] - increments[side])
                < 0.001
                and row[84, cy + (30 if supply else -45)]
                == "%.1f / %.1f / %.1f"
                % (fan["required_pa"], fan["loaded_pa"], fan["available_pa"]),
                "pressure label " + k,
            )
        require(
            row[x - 2, cy + (72 if supply else -76)]
            == "%s D%.0f %.1f" % (main, trunk["diameter_mm"], trunk["flow_m3h"] / 3.6),
            "main label " + k,
        )
        require(
            row[x, y - 10]
            == "D%.1f %.1f L/s"
            % (parts[branch]["diameter_mm"], route["duty_m3h"] / 3.6),
            "branch label " + k,
        )
        for h in heaters:
            require(
                row[x - 2, cy + (49 if supply else -54)] == h, "missing heater " + k
            )
    require(
        f"{len(terms) + len(separate)} terminals / {len(plan['rooms'])} rooms / {12 * len(plan['rooms'])} traverse readings per sample"
        in text,
        "report scope",
    )
    return len(terms)
