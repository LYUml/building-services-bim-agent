"""Independent checks on trusted local optimization examples. No imports from BSA."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import sqlite3
from contextlib import closing


def require(ok, message):
    if not ok:
        raise ValueError(message)


def near(a, b, metric):
    require(math.isclose(a, b, abs_tol=1e-7, rel_tol=1e-9), f"{metric}: {a} differs from {b}")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rows(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def annual(folder, metrics, *, residential):
    # Check the native meter independently of both the optimizer and its energy adapter.
    path = (folder / "eplusout.sql").resolve()
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        series = db.execute("""
            SELECT t.Month, t.Day, t.Hour, d.Value
            FROM ReportData d JOIN ReportDataDictionary v USING(ReportDataDictionaryIndex)
            JOIN Time t USING(TimeIndex)
            JOIN EnvironmentPeriods e USING(EnvironmentPeriodIndex)
            WHERE v.Name = 'Electricity:Facility' AND v.Units = 'J' AND v.IsMeter = 1
              AND v.ReportingFrequency = 'Hourly' AND e.EnvironmentType = 3
              AND t.Interval = 60 AND COALESCE(t.WarmupFlag, 0) = 0
            ORDER BY t.TimeIndex
        """).fetchall()
    require(len(series) == len({s[:3] for s in series}) == 8760, "Expected one normal weather year")
    near(math.fsum(s[3] for s in series) / 3600000, metrics["electricity_kwh"], "native electricity")
    near(max(s[3] for s in series) / 3600000, metrics["peak_electric_kw"], "hourly electrical peak")
    if residential:
        zones = rows(folder.parent / "zones.csv")
        near(sum(float(z["outside_or_unavailable_h"]) for z in zones),
             metrics["awake_discomfort_h"], "room-hours")
        near(sum(float(z["rated_cooling_w"]) for z in zones) / 1000,
             metrics["installed_cooling_kw"], "installed cooling")
    else:
        for t, line in zip(series, rows(folder / "hourly.csv"), strict=True):
            require(t[:3] == tuple(int(line[k]) for k in ("month", "day", "hour_ending")), "Wrong hour")
            watts = math.fsum(float(line[k]) for k in ("lighting_w", "ptac_w", "ventilation_fan_w", "equipment_w"))
            near(t[3] / 3600, watts, "end-use reconciliation")


def optics(folder, metrics):
    values = []
    count = 0
    for room in sorted(folder.glob("R*")):
        scene = read(room / "scene.json")
        count += len(scene["luminaires"])
        sensors = rows(room / "simulation/illuminance.csv")
        require(len(scene["sensors"]) == len(sensors), "Lost optical sensors")
        lux = [float(r["total_lux"]) for r in sensors]
        average = math.fsum(lux) / len(lux)
        values.append((average, min(lux), min(lux) / average if average else 0))
    for i, k in enumerate(("lowest_room_average_lux", "minimum_lux", "minimum_uniformity")):
        near(min(r[i] for r in values), metrics[k], k)
    require(count == metrics["luminaire_count"], "Lost lighting fixtures")


def factor(re, relative):
    if re < 2000:
        return 64 / re
    require(re >= 4000, "Transition flow is outside this test")
    # Bisect the implicit Darcy equation on 1/sqrt(f), independent of the host solver.
    low, high = 1., 100.
    for _ in range(60):
        x = (low + high) / 2
        if x + 2 * math.log10(relative / 3.7 + 2.51 * x / re) < 0:
            low = x
        else:
            high = x
    return 1 / x ** 2


def air(folder, spec, row):
    cfg = spec["air"]
    rho = cfg["fluid"]["density_kg_m3"]
    mu = cfg["fluid"]["dynamic_viscosity_pa_s"]
    elements = {e["uid"]: e for e in read(folder / "model.json")["elements"]}
    paths, skin = {}, []
    for uid, seg in cfg["segments"].items():
        duct = elements[uid]
        inlet, = (p for p in duct["ports"] if p["direction"] == "in")
        outlet, = (p for p in duct["ports"] if p["direction"] == "out")
        d = inlet["size_m"][0]
        length = math.dist(inlet["origin_m"], outlet["origin_m"])
        skin.append(math.pi * d * length)
        v = 4 * inlet["flow_l_s"] / (1000 * math.pi * d * d)
        f = factor(rho * v * d / mu, seg["roughness_m"] / d)
        loss = rho * v * v * (seg["minor_k"] + f * length / d) / 2
        paths[outlet["peers"][0][0]] = (inlet["peers"][0][0], loss)
    pressures = []
    for end, required in cfg["terminal_pa"].items():
        for _ in range(len(paths)):
            if end not in paths:
                break
            end, loss = paths[end]
            required += loss
        require(elements[end]["role"] == "equipment", "Unrooted air path")
        pressures.append(required)
    command = max(pressures) + cfg["fan"]["controls"][row["choices"]["fan_control"]]["reserve_pa"]
    near(command, row["metrics"]["fan_pressure_pa"], "critical pressure")
    near(math.fsum(skin), row["metrics"]["duct_surface_m2"], "duct skin")


def check(root, problem):
    report = read(root / "search.json")
    spec = read(problem)
    with problem.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == report["inputs"]["problem"], "Wrong study")
    require(report["policy"] == spec["policy"], "Changed policy")
    cases, domain = report["candidates"], report["variables"]
    points = {tuple(r["choices"][k] for k in sorted(domain)) for r in cases}
    total = math.prod(len(choices) for choices in domain.values())
    require(len(points) == len(cases) == report["evaluated_count"], "Repeated or missing candidates")
    require(total == report["space_size"] and (len(points) == total) == report["search_complete"], "Coverage")
    goals = spec["policy"]["objectives"]
    feasible = {}
    for i, row in enumerate(cases, 1):
        require(row["id"] == f"C{i:05d}", "Unexpected trial identity")
        folder = root / row["id"]
        require(set(row["choices"]) == set(domain) and all(
            row["choices"][k] in values for k, values in domain.items()), "Off-grid candidate")
        m = row["metrics"]
        if "fan_pressure_pa" in m:
            air(folder, spec, row)
        if "electricity_kwh" in m:
            residential = spec["evaluator"] == "roomair"
            target = {"roomair": "base", "annual": ".", "coupled": "annual"}[spec["evaluator"]]
            annual(folder / target, m, residential=residential)
        if "minimum_lux" in m:
            n = domain["lighting"].index(row["choices"]["lighting"]) + 1
            optics(root / "lighting" / f"L{n:03d}", m)
        require(row["feasible"] == (not row["failures"]), "Inconsistent feasible flag")
        if not row["feasible"]:
            continue
        for c in spec["policy"]["constraints"]:
            x = m[c["metric"]]
            require(x >= c["value"] if c["op"] == ">=" else x <= c["value"], "Constraint violation")
        feasible[row["id"]] = [m[k] if g["sense"] == "min" else -m[k] for k, g in goals.items()]
    weights = [g["weight"] / g["scale"] for g in goals.values()]

    def rank(key):
        return math.fsum(x * w for x, w in zip(feasible[key], weights, strict=True)), key

    # All-pairs reference algorithm, with strict dominance and ties retained.
    front = [i for i, p in feasible.items()
             if not any(all(b <= a for a, b in zip(p, q, strict=True)) and p != q
                        for q in feasible.values())]
    require(len(feasible) == report["feasible_count"], "Feasibility count")
    require(set(front) == set(report["pareto_ids"]), "Incorrect Pareto membership")
    require(min(front, key=rank, default=None) == report["selected_id"], "Incorrect preference selection")
    return dict(example=root.name, trials=len(cases), feasible=len(feasible), front=len(front),
                selected=report["selected_id"], complete=report["search_complete"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("problem", type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.root, args.problem)))
