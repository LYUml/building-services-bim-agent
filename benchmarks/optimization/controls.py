"""Independent audit of the matched AC026 thermostat grids. No BSA imports or solver writes."""

import argparse
import csv
from hashlib import sha256
from itertools import product
import json
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_grid(path, count):
    raw = (path / "search.json").read_bytes()
    study = json.loads(raw)
    require(study["search_complete"] and study["space_size"] == study["evaluated_count"] == count, "Grid coverage")
    table = {}
    for i, row in enumerate(study["candidates"], 1):
        require(row["id"] == f"C{i:05d}" and row["feasible"] == (not row["failures"]), "Invalid trial")
        folder = path / row["id"]
        with (folder / "zones.csv").open(encoding="utf8", newline="") as fp:
            zones = sorted(csv.DictReader(fp), key=lambda z: z["zone"])
        require([z["zone"] for z in zones] == [f"Z{i:03d}" for i in range(1, 8)], "Incorrect zone IDs")
        key = tuple(tuple(float(z[k]) for z in zones) for k in ("heat_c", "cool_c"))
        require(key not in table, "Repeated physical setpoints")
        table[key] = (folder, row)
    require(len(table) == count, "Missing physical setting")
    inputs = {k: study["inputs"][k] for k in ("model", "epw", "energyplus")}
    return table, inputs, sha256(raw).hexdigest()


def compare(main, other, count):
    shared = main.keys() & other.keys()
    require(len(shared) == count, "Different number of shared physical assignments")
    for key in shared:
        a, u = main[key]
        b, v = other[key]
        for field in ("metrics", "failures", "feasible", "score"):
            require(u[field] == v[field], f"Different {field} in {a} and {b}")
        for name in ("base/in.idf", "plan.json", "zones.csv"):
            require((a / name).read_bytes() == (b / name).read_bytes(), f"Different {name} in {a} and {b}")
    return len(shared)


def observe(row):
    folder, trial = row
    zones = json.loads((folder / "annual.json").read_bytes())["base"]["zones"]
    deficits = []
    for key in sorted(zones):
        z = zones[key]
        pair = tuple(z[k]["hours"] - z[k]["inside_hours"] for k in ("comfort", "sensitivity"))
        require((z["comfort"]["vr_ms"], z["sensitivity"]["vr_ms"]) == (0.1, 0.2), "Changed comfort speeds")
        deficits.append(pair)
    a, b = map(sum, zip(*deficits))
    require(a == trial["metrics"]["awake_discomfort_h"] and len(deficits) == 7, "Discomfort total")
    independent = max(sum(values) for values in product(*deficits))
    return dict(id=trial["id"], electricity_kwh=trial["metrics"]["electricity_kwh"], primary=a,
                sensitivity=b, common=max(a, b), independent=independent, by_room=deficits)


def best(rows, metric):
    return min(rows, key=lambda r: (r[metric], r["electricity_kwh"], r["id"]))


def compare_partitions(table):
    """Determine membership from actual room temperatures, independently of the option IDs."""
    reference = observe(table[((23.0,) * 7, (24.5,) * 7)])
    values = {k: observe(v) for k, v in table.items() if v[1]["feasible"]}
    require(reference["id"] in {v["id"] for v in values.values()}, "Reference failed")
    cap = reference["electricity_kwh"]
    comparison = []
    for heat, cool in ((1, 1), (7, 1), (1, 2), (7, 2)):
        keys = [(h, c) for h, c in table if (heat == 7 or len(set(h)) == 1) and (cool == 2 or len(set(c)) == 1)]
        require(len(keys) == 2**heat * 5**cool, "Invalid control partition")
        valid = [values[k] for k in keys if k in values]
        allowed = [r for r in valid if r["electricity_kwh"] <= cap]
        choice = best(allowed, "primary")
        comparison.append(dict(heating_groups=heat, cooling_groups=cool, total=len(keys), feasible=len(valid),
                               under_cap=len(allowed), selected=choice, change_kwh=choice["electricity_kwh"] - cap,
                               change_primary=choice["primary"] - reference["primary"]))
    under_cap = [r for r in values.values() if r["electricity_kwh"] <= cap]
    sensitivity = {k: best(under_cap, k) for k in ("primary", "sensitivity", "common", "independent")}
    protection = {}
    for name, checks in [("primary", (0,)), ("both", (0, 1))]:
        protected = [r for r in values.values() if all(
            new[i] <= prior[i] for new, prior in zip(r["by_room"], reference["by_room"]) for i in checks)]
        protection[name] = dict(count=len(protected), under_cap=sum(r["electricity_kwh"] <= cap for r in protected),
                                selected=best(protected, "electricity_kwh"))
    return dict(reference=reference, matched=comparison, comfort_under_cap=sensitivity,
                no_room_worse=protection, lowest_energy=best(list(values.values()), "electricity_kwh"))


def check(root):
    main, inputs, digest = read_grid(root / "seasonal-zones", 3200)
    heat = (22.8, 23.0)
    cool = (24.0, 24.5, 24.75, 25.0, 25.5)
    required = {(h, (a, a, a, a, b, a, b)) for h in product(heat, repeat=7) for a, b in product(cool, repeat=2)}
    require(main.keys() == required, "Missing or unexpected temperature combinations")
    shared = {}
    for name, count, overlap in [("cooling-check", 10, 10), ("seasonal", 384, 384),
                                 ("low-static", 128, 128), ("low-static-full", 2187, 128)]:
        other, sources, data = read_grid(root / name, count)
        require(sources == inputs, f"Building, weather or engine changed in {name}")
        shared[name] = dict(ledger_sha256=data, matched=compare(main, other, overlap))
    return dict(ledger_sha256=digest, shared=shared, **compare_partitions(main))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Parent of the five completed AC026 studies")
    print(json.dumps(check(parser.parse_args().root), allow_nan=False, indent=2))
