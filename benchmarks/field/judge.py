"""Pre-registered data-only review for either anonymous plan. No authoring imports."""

from collections import defaultdict, Counter
import json
import math
from pathlib import Path
from itertools import combinations
import shapely as sh
from shapely.geometry import Point, LineString
from reference import calculate, facades

OUT = {
    "SHAFT",
    "VOID",
    "STAIRCASE",
    "STAIRS",
    "ELEVATOR",
    "COLUMN",
    "WINTERGARTEN",
    "TERRACE",
    "BALCONY",
    "OUTDOOR_VOID",
    "LOGGIA",
}
FORBIDDEN = {"SHAFT", "VOID", "STAIRS", "STAIRCASE", "ELEVATOR", "COLUMN"}


def read(p):
    def unique(items):
        if len(dict(items)) != len(items):
            raise ValueError("duplicate key")
        return dict(items)

    return json.loads(Path(p).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def positive(v):
    return type(v) in (float, int) and math.isfinite(v) and v > 0


def xy(v):
    return (
        isinstance(v, list)
        and len(v) == 2
        and all(
            type(t) in (int, float) and math.isfinite(t) and abs(t) < 1e6 for t in v
        )
    )


def close(a, b, rel=0.05, abs_=1e-5):
    return (
        type(a) in (int, float)
        and math.isfinite(a)
        and abs(a - b) <= max(abs_, rel * abs(b))
    )


def targets(rooms, b):
    s = {}
    e = {}
    for r in rooms:
        k = r["kind"]
        if k in b["supply_m3h"]:
            s[r["id"]] = max(b["supply_m3h"][k], r["p"].area * b["air"]["area_m3h_m2"])
        if k in b["extract_m3h"]:
            e[r["id"]] = b["extract_m3h"][k]
    total = max(sum(s.values()), sum(e.values()))
    return {
        i: (role, total * q / sum(side.values()))
        for side, role in ((s, "S"), (e, "E"))
        for i, q in side.items()
    }, total


def loss(r, b):
    water = r["service"] in ("F", "R")
    cfg = b["water" if water else "air"]
    d = r["bore_mm"] / 1000
    v = 4 * r["flow"] / (1000 if water else 3600) / (math.pi * d * d)
    re = v * d / (1.31e-6 if water else 1.51e-5)
    if re < 2000:
        f = 64 / re
    else:
        f = 0.04
        for _ in range(16):
            f = (
                -2
                * math.log10(
                    cfg["roughness_mm"] / (3700 * d)
                    + 2.51 / (max(4000, re) * math.sqrt(f))
                )
            ) ** -2
    bends = len(r["points"]) - 2
    z = cfg["fittings_k_per_leg"] if water else cfg["branch_k"]
    dyn = cfg["rho"] * v * v / 2
    pa_m = dyn * f / d
    dp = pa_m * r["line"].length + (z + b["air"]["turn_k"] * bends) * dyn
    ok = v <= cfg["max_velocity_ms"] + 0.0001 and (
        not water or pa_m <= cfg["max_pa_m"] + 0.01
    )
    return dp, ok


def review(model, b, plan):
    checks = []

    def record(key, obj, ok, **facts):
        checks.append(dict(test=key, object=str(obj), passed=bool(ok), **facts))

    floors = defaultdict(list)
    groups = defaultdict(list)
    for row in model["elements"]:
        e = dict(row, p=sh.from_wkt(row["wkt"]))
        floors[e["floor"]].append(e)
        if (
            e["category"] == "area"
            and e["usage"] == "RESIDENTIAL"
            and e["kind"] not in OUT
            and e["unit"]
        ):
            groups[(e["floor"], e["unit"])].append(e)
    masks = {f: facades(items) for f, items in floors.items()}
    zs = [r["z"] for rs in groups.values() for r in rs]
    supplied = plan.get("units", [])
    actual = Counter((str(u.get("floor")), str(u.get("unit"))) for u in supplied)
    record("scope", model["building"], actual == Counter(groups.keys()))
    a = b["air"]
    all_hours = []
    lengths = 0
    turns = 0
    for key, rooms in groups.items():
        floor, unit = key
        us = [u for u in supplied if (str(u.get("floor")), str(u.get("unit"))) == key]
        u = us[0] if len(us) == 1 else {}
        label = floor + "/" + unit
        target, total = targets(rooms, b)
        supply = {i for i, (role, q) in target.items() if role == "S"}
        room_data = u.get("rooms", [])
        record(
            "room_list",
            label,
            Counter(x.get("id") for x in room_data) == Counter(supply),
        )
        valid_hrv = b["products"]["hrv_m3h_at_200pa"].get(u.get("hrv"), 0) >= total > 0
        record("hrv", label, valid_hrv, required_m3h=round(total, 2))
        hub = u.get("hub")
        center = Point(hub) if xy(hub) else None
        clear = center is not None and any(
            r["p"].covers(center.buffer(a["hub_clear_m"] - 0.0001)) for r in rooms
        )
        record("hub", label, clear)
        valid = defaultdict(list)
        routed = []
        problems = []
        allowed = sh.union_all([r["p"] for r in rooms]).buffer(0.25).buffer(-0.25)
        other = sh.union_all(
            [
                i["p"]
                for i in floors[floor]
                if i["kind"] in FORBIDDEN
                or i["category"] == "area"
                and i["unit"] != unit
            ]
        )
        okay = allowed.difference(other).buffer(0.001)
        by_id = {r["id"]: r for r in rooms}
        for j, r in enumerate(u.get("branches", [])):
            k = r.get("room")
            role = r.get("service")
            side = b["air" if role in ("S", "E") else "water"]
            points = r.get("points", [])
            if (
                k not in target
                or role not in ([target[k][0]] + (["F", "R"] if k in supply else []))
                or r.get("bore_mm") not in side["inside_mm"]
                or not positive(r.get("flow"))
                or not 2 <= len(points) <= 300
                or not all(map(xy, points))
            ):
                problems.append(j)
                continue
            line = LineString(points)
            rr = dict(
                r, line=line, end=Point(points[-1]), radius=r["bore_mm"] / 2000 + 0.009
            )
            valid[(k, role)].append(rr)
            routed.append(rr)
            lengths += line.length
            turns += len(points) - 2
            rr["dp"], size_ok = loss(rr, b)
            rr["path"] = (
                clear
                and abs(center.distance(Point(points[0])) - 0.41) < 0.011
                and line.is_simple
                and line.length > 0.05
                and center.distance(line) >= 0.38
                and okay.covers(line.buffer(rr["radius"], cap_style="flat"))
                and by_id[k]["p"].contains(rr["end"])
            )
            rr["size"] = size_ok and close(rr.get("pa"), rr["dp"], 0.03, 0.25)
        record(
            "branch_schema", label, not problems and len(routed) > 0, invalid=problems
        )
        for x, y in combinations(routed, 2):
            if (
                x["service"] == y["service"]
                and x["line"].distance(y["line"]) < x["radius"] + y["radius"] - 0.0001
            ):
                x["path"] = y["path"] = False
        sums = {
            role: sum(r["flow"] for r in routed if r["service"] == role)
            for role in ("S", "E")
        }
        record(
            "balance",
            label,
            all(abs(v - total) <= 0.1 for v in sums.values()),
            actual=sums,
        )
        for k, (role, q) in target.items():
            lines = valid[k, role]
            n = math.ceil(q / a["max_branch_m3h"] - 1e-9)
            exact = len(lines) == n
            record(
                "duty",
                k,
                exact and all(abs(t["flow"] - q / n) <= 0.1 for t in lines),
                expected_m3h=round(q, 4),
            )
            record(
                "placement",
                k,
                exact
                and all(
                    t["end"].distance(by_id[k]["p"].boundary) >= a["edge_m"] - 0.0001
                    and by_id[k]["p"].contains(t["end"])
                    for t in lines
                )
                and all(
                    i["end"].distance(j["end"]) >= a["spacing_m"] - 0.0001
                    for i, j in combinations(lines, 2)
                ),
            )
            record("air_path", k, exact and all(t["path"] for t in lines))
            record(
                "air_pressure",
                k,
                exact
                and all(
                    t["size"] and t["dp"] + a["fixed_pa"] <= a["external_pa"] + 0.01
                    for t in lines
                ),
            )
            if role != "S":
                continue
            peaks, water, hours = calculate(
                by_id[k], q, masks[floor], b, min(zs), max(zs)
            )
            all_hours.append(hours)
            matching = [r for r in room_data if r.get("id") == k]
            sub = matching[0] if len(matching) == 1 else {}
            calc = sub.get("peaks_w", [])
            record(
                "thermal",
                k,
                len(calc) == 3
                and all(close(x, y, 0.05, 10) for x, y in zip(calc, peaks)),
                reference_w=[round(float(y), 2) for y in peaks],
            )
            cap = b["products"]["fcu_sensible_latent_heat_kw"].get(sub.get("fcu"), [])
            record(
                "coil",
                k,
                len(cap) == 3
                and all(
                    limit * 1000 + 1 >= demand * b["loads"]["coil_margin"]
                    for demand, limit in zip(peaks, cap)
                ),
            )
            f, r = valid[k, "F"], valid[k, "R"]
            pair = len(f) == len(r) == 1
            record(
                "water_duty",
                k,
                pair and all(close(t["flow"], water, 0.05, 0.001) for t in f + r),
                reference_ls=round(float(water), 6),
            )
            record(
                "water_path",
                k,
                pair
                and f[0]["end"].distance(r[0]["end"]) < 0.01
                and all(t["path"] for t in f + r),
            )
            record(
                "water_pressure",
                k,
                pair
                and all(t["size"] for t in f + r)
                and sum(t["dp"] for t in f + r) + b["water"]["coil_valves_pa"]
                <= b["water"]["loop_pa"],
            )
    ref = [[sum(q) for q in zip(*step)] for step in zip(*all_hours)]
    performance = plan.get("performance", {}).get("hourly_w", [])
    hourly = len(performance) == 48 and all(
        len(got) == 3 and all(close(x, y, 0.05, 15) for x, y in zip(got, expected))
        for got, expected in zip(performance, ref)
    )
    record("coincident_profile", model["building"], hourly)
    counts = Counter(c["test"] for c in checks)
    errors = [c for c in checks if not c["passed"]]
    failed = Counter(c["test"] for c in errors)
    return dict(
        checks=len(checks),
        passed=len(checks) - len(errors),
        all_pass=not errors,
        failed_by_type=dict(failed),
        total_by_type=dict(counts),
        length_m=round(lengths, 2),
        turns=turns,
        records=checks,
    )


if __name__ == "__main__":
    import sys

    model, brief, submission, out = sys.argv[1:]
    result = review(read(model), read(brief), read(submission))
    Path(out).write_text(json.dumps(result, indent=2), encoding="utf8")
    print({k: v for k, v in result.items() if k != "records"})
