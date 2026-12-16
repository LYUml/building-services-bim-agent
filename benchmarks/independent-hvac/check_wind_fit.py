"""Read-only check of rejected corridors and reopened parallel circuits on the development floor."""

from collections import defaultdict
import csv
from contextlib import closing
from functools import cache
from itertools import combinations
import json
import math
from pathlib import Path
import runpy
import sqlite3
import sys

from pypdf import PdfReader
import shapely as sh
from shapely.affinity import affine_transform

from check_program import require, read, sha

counts = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "operating" / "verify_wind.py")
)["counts"]


def windows(root, brief):
    """Run-time and station checks per thermal zone, including its parallel circuits."""

    @cache
    def readout(mode, zone, u, v):
        folder = root / "energy" / mode
        weather = folder / "climate.epw"
        sql = folder / "eplusout.sql"
        require(
            sha(weather) == brief["simulation"]["epw_sha256"]
            and sha(sql) == read(folder.parent / "annual.json")[mode]["sql_sha256"],
            "Exposure year",
        )
        with weather.open(encoding="latin1", newline="") as src:
            year = list(csv.reader(src))[8:]
        require(len(year) == 8760, "Wind year")
        with closing(
            sqlite3.connect(sql.resolve().as_uri() + "?mode=ro", uri=True)
        ) as con:
            return counts(con, year, zone, (u, v))

    return readout


def position(model, b, p, items=None):
    """Build rectangles from face dimensions in local coordinates, then place them."""
    zone = p["zone_key"]
    (room,) = [r for r in model["zones"] if r["key"] == zone]
    mount = model["mounts"][zone][p["mount"]]
    x, y = mount["anchor"]
    u, v = mount["along"]
    require(abs(math.hypot(u, v) - 1) < 1e-7, "Axis length")
    cfg = b["split"]
    prod = b["products"]["devices"][p["indoor"]]
    require(prod["outdoor"] == p["outdoor"], "Pair")
    (entry,) = [row for row in b["devices"] if row[0] == p["indoor"]]
    half = max(0.45, entry[7] / 2000 + 0.075)
    w, d, h = [millimetres / 1000 for millimetres in prod["size_mm"]]
    tol = cfg["setout_tolerance_m"]
    back = p["setback_m"]
    offset = p["depth_m"]
    span = p["span_m"]
    require(
        back in mount["setbacks_m"]
        and any(
            width == span and lo + tol - 1e-7 <= offset <= hi - tol + 1e-7
            for width, lo, hi in mount["depths"]
        ),
        "Surveyed station",
    )
    length = offset - half + back
    require(
        prod["min_m"] <= length - tol and length + tol <= prod["max_m"], "Line range"
    )
    ceiling = room["z"] + room["h"]
    z = ceiling - cfg["condenser_drop_m"]
    bottom = min(z - h / 2, room["z"] + b["limits"]["free_m"])
    top = max(z + h / 2, ceiling)

    def box(a, c, t):
        return affine_transform(sh.box(-t, a, t, c), [u, v, v, -u, x, y])

    limits = dict(
        outdoor=box(
            cfg["back_from_inner_face_m"] - 0.20,
            back + d + cfg["discharge_m"],
            w / 2 + cfg["access_side_m"],
        ),
        services=box(-offset - tol, back, 0.22),
        indoor=box(-offset - half - tol, -offset + half + tol, span / 2 + 0.51),
    )

    def pt(side, reach, height):
        return [x + u * side + v * reach, y + v * side - u * reach, height]

    if items is not None:
        key = p["key"][1:]
        axis = ceiling - 0.22
        for code, xyz in {
            "O": pt(0, back + d / 2, z),
            "U": pt(0, -offset, axis),
            "S": pt(p["sense"] * span / 2, -offset, axis),
            "R": pt(-p["sense"] * span / 2, -offset, axis),
        }.items():
            require(
                math.dist(items[code + key]["origin_m"], xyz) < 0.0002,
                "Reopened position " + code + key,
            )
        for kind, side, dz in (
            ("C", 0.15, -0.07),
            ("L", -0.15, 0.045),
            ("G", -0.015, 0.045),
        ):
            end = cfg["air_break_m"] if kind == "C" else back
            drop = (end + offset - half) * cfg["drain_grade"] if kind == "C" else 0
            pipe = items[kind + key]
            a, c = pipe["axis_m"]
            require(
                math.dist(a, pt(side, half - offset, axis + dz)) < 0.0002
                and math.dist(c, pt(side, end, axis + dz - drop)) < 0.0002,
                "Reopened line " + kind + key,
            )
            require(
                len(pipe["connectors"]) == 2
                and all(r["physically_connected"] for r in pipe["connectors"]),
                "Line continuity",
            )
    return dict(
        parts=limits,
        z=(bottom, top),
        bearing=(u, v),
        minimum=prod["min_m"] + half - back + tol,
    )


def contacts(a, b):
    low, high = max(a["z"][0], b["z"][0]), min(a["z"][1], b["z"][1])
    if low > high:
        return {}
    hits = {}
    for x, p in a["parts"].items():
        for y, q in b["parts"].items():
            if p.distance(q) > 1e-8:
                continue
            region = sh.intersection(p, q)
            if region.is_empty:
                region = sh.shortest_line(p, q)
            hits[x, y] = (region.area, region.bounds)
    return hits


def inspect_failure(model, b, row, held, counts_at):
    p = row["proposal"]
    key = row["key"]
    now = position(model, b, p)
    require(
        key == p["key"]
        and row["component_hours"]
        == counts_at("base", p["zone_key"], *now["bearing"])["component_hours"],
        "Rejected exposure",
    )
    others = {k: contacts(now, obj) for k, obj in held.items() if k != key}
    expected = {k for k, v in others.items() if v}
    require(
        expected and sorted(expected) == sorted(f["key"] for f in row["blocked_by"]),
        "Missing blocker",
    )
    for obj in row["blocked_by"]:
        other = obj["key"]
        hits = others[other]
        require(
            sorted(hits) == sorted((q["part"], q["against"]) for q in obj["contacts"]),
            "Wrong conflict components",
        )
        lo, hi = held[other]["z"]
        require(
            math.dist(obj["height_m"], [max(lo, now["z"][0]), min(hi, now["z"][1])])
            < 1e-6,
            "Conflict elevation",
        )
        for q in obj["contacts"]:
            area, bounds = hits[q["part"], q["against"]]
            require(
                abs(q["area_m2"] - area) <= 1e-8
                and math.dist(q["bounds_m"], bounds) <= 1.1e-6,
                "Conflict extents",
            )
    if row["stop"] == "Service corridor":
        # A shorter run is nested in every longer one. Even at the product
        # minimum the service strip must still hit a retained reservation.
        minimum = math.ceil(now["minimum"] * 200 - 1e-7)
        station = model["mounts"][p["zone_key"]][p["mount"]]
        tol = b["split"]["setout_tolerance_m"]
        options = [
            max(minimum, math.ceil((lo + tol) * 200 - 1e-7))
            for span, lo, hi in station["depths"]
            if span == p["span_m"] and hi - tol >= minimum / 200
        ]
        short = position(model, b, dict(p, depth_m=min(options) / 200))
        require(
            any(
                any(pair[0] == "services" for pair in contacts(short, h))
                for h in held.values()
            ),
            "Unexplained corridor refusal",
        )
        require(
            row["tests"] == 0 and row["accepted"] is None, "Incorrect depth decision"
        )
    elif row["accepted"]:
        target = row["accepted"]
        require(
            dict(target, depth_m=p["depth_m"]) == p
            and target["depth_m"] < p["depth_m"],
            "Unauthorized route change",
        )
        repaired = position(model, b, target)
        require(
            all(not contacts(repaired, h) for h in held.values()),
            "Recovered option still blocked",
        )
    else:
        raise ValueError("Independent depth evidence required for " + row["stop"])


def evaluate(model, b, plan, first, items, body, receipt, counts_at):
    study = plan["control_study"]["siting"]
    data = study["coordination"]
    current = {p["key"]: p for p in plan["choices"]}
    before = {p["key"]: p for p in first["choices"]}
    require(
        len(current) == len(plan["choices"]) == len(first["choices"])
        and current.keys() == before.keys() == study["rooms"].keys(),
        "Circuit scope",
    )
    installed = {}
    held = {}
    for key, p in current.items():
        now = position(model, b, p, items)
        installed[key] = now
        previous = position(model, b, before[key])
        record = study["rooms"][key]
        if not record["alternatives"]:
            held[key] = previous
        if record["fixed"] or key in held:
            require(p == before[key], "Unexpected installation change " + key)
        for label, where in (("selected", now), ("original", previous)):
            for mode in ("base", "near_rating"):
                values = counts_at(mode, p["zone_key"], *where["bearing"])
                require(
                    all(
                        values[k] == record[label][mode][k]
                        for k in (
                            "component_hours",
                            "cooling_hours",
                            "heating_hours",
                            "opposing_hours",
                        )
                    ),
                    "Exposure " + key,
                )
    for x, y in combinations(installed, 2):
        require(not contacts(installed[x], installed[y]), "Final clash " + x + " " + y)
    lines = defaultdict(list)
    seen = set()
    for q in data["blocked"]:
        key = q["key"]
        signature = json.dumps(q["proposal"], sort_keys=True)
        require(
            signature not in seen and key not in held and q["proposal"] != current[key],
            "Duplicate or installed rejection",
        )
        seen.add(signature)
        inspect_failure(model, b, q, held, counts_at)
        for blocker in q["blocked_by"]:
            for contact in blocker["contacts"]:
                pair = (
                    key,
                    contact["part"],
                    blocker["key"],
                    contact["against"],
                    q["stop"],
                )
                lines[pair].append(contact["area_m2"])
    for k, note in study["rooms"].items():
        n = sum(q["key"] == k for q in data["blocked"])
        require(n <= note["alternatives"], "Too many rejected options")
        if (
            len(held) + 1 == len(current)
            and study["status"] == "receiver_or_clearance"
            and k not in held
            and n
        ):
            require(
                n == note["alternatives"],
                "Not all single-circuit refusals independently located",
            )
    for (x, p, y, s, cause), areas in lines.items():
        require(
            body.count(f"{x} {p} {y} {s} {len(areas)} {max(areas):.3f} {cause}") == 1,
            "Incorrect conflict table",
        )
    summary = dict(
        blocked_options=len(seen),
        depth_trials=sum(r["tests"] for r in data["blocked"]),
        recovered_options=sum(r["accepted"] is not None for r in data["blocked"]),
        rejected_layouts=len(data["failed"]),
        retry_limit=data["retry_limit"],
    )
    require(receipt == summary, "Conflicts in receipt")
    require(
        not data["failed"] and not data["retry_limit"],
        "Ventilation retry needs separate performance audit",
    )
    if lines:
        require(
            f"Blocked options {len(seen)} / Shorter positions tested {summary['depth_trials']} / Eligible after retest {summary['recovered_options']} / Ventilation rejections 0"
            in body,
            "Wrong depth totals",
        )
    return dict(
        **summary,
        installed_circuits=len(current),
        clear_pairs=math.comb(len(current), 2),
        contacts=sum(map(len, lines.values())),
    )


def verify(root, capture):
    info = read(root / "issue.json")
    for name, file in (
        ("Proposal", "plan.json"),
        ("Brief", "inputs/brief.json"),
        ("Model", "inputs/building.json"),
        ("Annual", "energy/annual.json"),
        ("Revit", "Air.rvt"),
    ):
        require(sha(root / file) == info["sha256"][name], "Issue changed " + name)
    plan = read(root / "plan.json")
    require(
        sha(root / "Performance.pdf") == info["report_sha256"]
        and sha(root / "Control/original.json")
        == plan["control_study"]["original_sha256"],
        "Proposal and report identity",
    )
    api = read(capture / "reopen.json")["model"]
    require(
        api["sha256"] == info["sha256"]["Revit"]
        and sha(capture / "services.json") == api["capture_sha256"],
        "Native capture identity",
    )
    parts = read(capture / "services.json")["elements"]
    items = {c["mark"]: c for c in parts}
    require(len(items) == len(parts), "Duplicate marks")
    brief = read(root / "inputs/brief.json")
    require(
        "parallel_service" in brief["split"],
        "This check covers the parallel split exercise",
    )
    text = " ".join(
        " ".join(
            p.extract_text() for p in PdfReader(root / "Performance.pdf").pages
        ).split()
    )
    return evaluate(
        read(root / "inputs/building.json"),
        brief,
        plan,
        read(root / "Control/original.json"),
        items,
        text,
        info["outdoor_siting"]["coordination"],
        windows(root, brief),
    )


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]), Path(sys.argv[2])), allow_nan=False))
