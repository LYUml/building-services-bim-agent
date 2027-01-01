"""Independent checks on trusted local optimization examples. No imports from BSA."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import sqlite3
from contextlib import closing, contextmanager
from zipfile import ZipFile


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


def ac026(brief, plan, zone):
    """Rebuild the two clear segments, pressure path and conditional guard at the example's high tap."""
    # Samsung UK sheet p.2, DB68-08131A-03 pp.7 and 10, Titus TMRA p.1.
    # The 900 mm longitudinal allocation includes transition space. The 520 mm
    # end allowance is two half-terminal frames. See docs/energy/LOW_STATIC.md.
    indoor, outdoor = "AC026BNLDKG/EU", "AC026RXADKG/EU"
    require(brief["devices"] == [[indoor, outdoor, 2400, 1900, 3300, 133, 25, 900, 254]]
            and plan["indoor"] == zone["indoor"] == indoor and plan["outdoor"] == zone["outdoor"] == outdoor
            and plan["room"] == zone["room_id"] and plan["key"] == zone["zone"], "Different AC026 selection")
    require(plan["q_lps"] == float(zone["supply_l_s"]) == 133 and plan["diameter_mm"] == 254,
            "Different high-tap duty")
    sx, sy, rx, ry = plan["coords"]
    length = math.hypot(sx - rx, sy - ry) - 0.900 - 0.520
    near(length, plan["duct_m"], "clear duct length")
    near(length, float(zone["duct_m"]), "scheduled duct length")
    diameter = .254
    velocity = .133 / (math.pi * (diameter / 2) ** 2)
    flow_cfm = .133 * 60 / .3048**3
    require(273 <= flow_cfm <= 327, "High tap outside terminal interval")
    terminal = (.033 + (.047 - .033) * (flow_cfm - 273) / (327 - 273)) * 249.08891
    limits = brief["limits"]
    head = .5 * brief["loads"]["rho"] * velocity**2
    duty = head * (limits["friction_factor"] * length / diameter + limits["k"]) + terminal + limits["return_pa"]
    screen = plan["product_screen"]
    pressure = screen["pressure"]
    near(velocity, plan["velocity_ms"], "velocity")
    near(terminal, plan["terminal_pa"], "terminal")
    near(duty, plan["external_pa"], "duty")
    near(duty, float(zone["external_pa"]), "scheduled duty")
    near(duty, pressure["duty_pa"], "product duty")
    near(25 - duty, float(zone["spare_pa"]), "available pressure")
    near(25 - duty, pressure["spare_pa"], "product margin")
    require(not screen["field_verified"] and not screen["installation_verified"] and not pressure["commissioned"]
            and not pressure["filter_and_transitions_verified"], "Unexpected installation approval")
    for step, case in zip((2, 5, 10), pressure["assumed_extra_loss"], strict=True):
        require(case["add_pa"] == step and case["within_target"] == (duty + step <= 25), "Different pressure stress")
        near(25 - duty - step, case["margin_pa"], "stress margin")
    heights = screen["mounting"]
    for leg in ("supply", "return_air"):
        near(round(length * 500, 4), heights["length_mm"][leg], leg + " clear length")
    top = float(zone["height_m"]) * 1000
    base = top - 220 - 199 / 2
    near(base - 2200, heights["centred_base_margin_mm"], "centred height margin")
    near(top - base - 199, heights["top_gap_mm"], "upper gap")
    near(base - (top - 440), heights["bottom_gap_mm"], "lower gap")
    require(heights["run_requirement_applied"] == (base <= 2500), "Different guard applicability")
    holds = []
    if base < 2200:
        holds.append("below_minimum_unit_height")
    if min(top - base - 199, base - (top - 440)) < 20:
        holds.append("insufficient_casing_clearance")
    if base <= 2500 and length * 500 < 300:
        holds.extend(["supply_below_guard_length", "return_air_below_guard_length"])
    require(holds == heights["holds"], "Changed height or guard screen")
    require(screen["access_both_hands"] == plan["access_both_hands"], "Different service-hand finding")
    if not plan["access_both_hands"]:
        holds.append("unresolved_access_hand")
    require(holds == screen["holds"], "Changed AC026 exclusions")
    speeds = {p["q_lps"]: p["status"] for p in plan["speed_checks"]}
    require(set(speeds) == {92, 108, 133} and speeds[92] == "review", "Missing low-speed review")
    return holds


def dwelling(folder, row, sources):
    """Check the eligibility of rejected rooms as well as the selected installation."""
    observed = read(folder / "source.json")
    cfg = observed["configuration"]
    sim = cfg["brief"]["simulation"]
    require(observed["choices"] == row["choices"], "Different control or equipment choices")
    for name in ("model", "epw", "energyplus"):
        key = "engine" if name == "energyplus" else name
        require(observed["inputs"][key] == sources[name], "Different source for " + name)
    case = read(folder / "annual.json")["base"]
    meters = case["meters"]
    hvac = ("Heating:Electricity", "Cooling:Electricity", "Fans:Electricity")
    near(sum(meters[k]["kwh"] for k in hvac), row["metrics"]["hvac_kwh"], "HVAC electricity")
    near(sum(m["kwh"] for k, m in meters.items() if k != "Electricity:Facility"),
         row["metrics"]["electricity_kwh"], "residential end uses")
    for key, meter in meters.items():
        require(len(meter["monthly_kwh"]) == 12, "Incomplete months")
        near(sum(meter["monthly_kwh"]), meter["kwh"], key)
    failed = []
    zones = rows(folder / "zones.csv")
    require(len(zones) == len(case["zones"]) == len({z["zone"] for z in zones}), "Zone coverage")
    alternate = any(d[0] == "AC026BNLDKG/EU" for d in cfg["brief"].get("devices", ()))
    if alternate:
        plan = read(folder / "plan.json")["rooms"]
        circuits = {p["key"]: p for p in plan}
        proof = read(folder / "result.json")["details"]["product_screens"]
        require(len(circuits) == len(plan) == len(zones) and set(circuits) == set(proof) == set(case["zones"]),
                "AC026 room coverage changed")
        near(min(float(z["spare_pa"]) for z in zones), row["metrics"]["min_spare_pa"], "minimum pressure")
        near(sum(float(z["duct_m"]) for z in zones), row["metrics"]["duct_length_m"], "total clear length")
        near(2.4 * len(zones), row["metrics"]["installed_cooling_kw"], "UK total cooling duty")
    for z in zones:
        name = z["zone"]
        annual_zone = case["zones"][name]
        awake = 365 * len(sim["awake_hours"])
        require(int(z["awake_h"]) == awake, "Wrong awake schedule")
        for key in ("comfort", "sensitivity"):
            detail = annual_zone[key]
            fraction = detail["inside_hours"] / awake
            near(fraction, float(z[key + "_fraction"]), "awake fraction")
            status = ("fail" if fraction < sim["comfort_fraction"] else
                      "review" if detail["unavailable_hours"] else "pass")
            require(z[key + "_status"] == status, "Wrong zone comfort screen")
        require(int(z["outside_or_unavailable_h"]) == awake - annual_zone["comfort"]["inside_hours"],
                "Incorrect room-hours")
        unmet = float(z["unmet_heating_h"]) + float(z["unmet_cooling_h"])
        rules = [(z["capacity_pass"] == "True", "catalogue capacity"),
                 (z["geometry_pass"] == "True", "plan throw or coverage"),
                 (float(z["spare_pa"]) >= 0, "fan static pressure"),
                 (unmet <= sim["unmet_h_limit"], "annual unmet time"),
                 (z["comfort_status"] == "pass", "awake thermal comfort")]
        failed.extend(f"{name} failed {reason}" for passed, reason in rules if not passed)
        if alternate:
            require(circuits[name]["product_screen"] == proof[name], "Different product evidence")
            failed.extend(f"{name} failed {reason}" for reason in ac026(cfg["brief"], circuits[name], z))
    require(len(case["warnings"]) == row["metrics"]["warning_count"], "Unexpected warning count")
    if cfg["warning_policy"] == "require_valid_coil_ranges":
        log = (folder / "base/eplusout.err").read_text(encoding="utf8", errors="replace")
        for warning in case["warnings"]:
            if "coil:" in warning.lower() and "out of range" in warning.lower():
                require(warning in log, "Missing native coil warning")
                failed.append("Equipment outside the simulated coil range. " + warning)
    return failed


def setpoints(source, zones):
    """Expand each declared partition independently and check the recorded zone schedule."""
    cfg = source["configuration"]
    assigned = {z["zone"]: z["room_id"] for z in zones}
    require(len(assigned) == len(zones) == len(set(assigned.values())), "Ambiguous zone or room")
    targets = {}
    for mode, key in (("heating", "heat_c"), ("cooling", "cool_c")):
        options = cfg["options"][mode]
        groups = cfg.get(mode + "_groups")
        if groups is None:
            common = options[source["choices"][mode]]
            near(common, source[key], "common " + mode)
            values = dict.fromkeys(assigned, common)
        else:
            members = [zone for group in groups.values() for zone in group]
            require(sorted(members) == sorted(assigned) and source["zone_ids"] == assigned, "Wrong group rooms")
            values = {zone: options[source["choices"][mode + "." + group]]
                      for group, items in groups.items() for zone in items}
            require(values == source[mode + "_c_by_zone"], "Wrong " + mode + " group temperatures")
        for row in zones:
            zone = row["zone"]
            near(float(row[key]), values[zone], zone + " " + mode)
            targets[zone, "Zone Thermostat " + mode.title() + " Setpoint Temperature"] = values[zone]
    return targets


def thermostat_series(db, targets):
    """Each of the 8,760 observations must lie between its checked minimum and maximum."""
    records = db.execute("""
        SELECT v.KeyValue, v.Name, count(d.Value), count(DISTINCT d.TimeIndex), min(d.Value), max(d.Value)
        FROM ReportData d JOIN ReportDataDictionary v USING(ReportDataDictionaryIndex)
        JOIN Time t USING(TimeIndex)
        JOIN EnvironmentPeriods e USING(EnvironmentPeriodIndex)
        WHERE d.ReportDataDictionaryIndex IN (
            SELECT ReportDataDictionaryIndex FROM ReportDataDictionary
            WHERE Name IN ('Zone Thermostat Heating Setpoint Temperature',
                           'Zone Thermostat Cooling Setpoint Temperature')
              AND Units = 'C' AND ReportingFrequency = 'Hourly'
        ) AND e.EnvironmentType = 3 AND t.Interval = 60 AND COALESCE(t.WarmupFlag, 0) = 0
        GROUP BY v.KeyValue, v.Name
    """).fetchall()
    require({(z, name) for z, name, *_ in records} == set(targets), "Wrong native thermostat coverage")
    for zone, name, count, unique, low, high in records:
        require(count == unique == 8760, "Incomplete hourly thermostat data")
        near(low, targets[zone, name], zone + " minimum " + name)
        near(high, targets[zone, name], zone + " maximum " + name)


@contextmanager
def native_meter(folder, residential):
    root = folder.parent if residential else folder
    bundle = root / "native.zip"
    if bundle.is_file():
        name = "base/eplusout.sql" if residential else "eplusout.sql"
        with ZipFile(bundle) as archive:
            raw = archive.read(name)
        require(hashlib.sha256(raw).hexdigest() == read(root / "evidence.json")["files"][name],
                "Archived SQL digest")
        with closing(sqlite3.connect(":memory:")) as db:
            db.deserialize(raw)
            db.execute("PRAGMA query_only=ON")
            yield db
    else:
        path = (folder / "eplusout.sql").resolve()
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            yield db


def annual(folder, metrics, *, residential):
    # Check the native meter independently of both the optimizer and its energy adapter.
    with native_meter(folder, residential) as db:
        if residential:
            zones = rows(folder.parent / "zones.csv")
            source = read(folder.parent / "source.json")
            thermostat_series(db, setpoints(source, zones))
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
        for key in ("comfort_fraction", "sensitivity_fraction"):
            near(min(float(z[key]) for z in zones), metrics["min_" + key], key)
        near(max(float(z["unmet_heating_h"]) + float(z["unmet_cooling_h"]) for z in zones),
             metrics["max_zone_unmet_h"], "thermostat unmet hours")
        near(sum(float(z["outside_or_unavailable_h"]) for z in zones),
             metrics["awake_discomfort_h"], "room-hours")
        near(sum(float(z["rated_cooling_w"]) for z in zones) / 1000,
             metrics["installed_cooling_kw"], "installed cooling")
    else:
        hourly = rows(folder / "hourly.csv")
        for t, line in zip(series, hourly, strict=True):
            require(t[:3] == tuple(int(line[k]) for k in ("month", "day", "hour_ending")), "Wrong hour")
            watts = math.fsum(float(line[k]) for k in ("lighting_w", "ptac_w", "ventilation_fan_w", "equipment_w"))
            near(t[3] / 3600, watts, "end-use reconciliation")
        for field in ("lighting", "ptac", "ventilation_fan", "equipment", "cooling_thermal", "heating_thermal"):
            near(math.fsum(float(line[field + "_w"]) for line in hourly) / 1000,
                 metrics[field + "_kwh"], field)
        if "fan_design_w" in metrics:
            near(max(float(line["ventilation_fan_w"]) for line in hourly),
                 metrics["fan_design_w"], "hourly ventilation fan input")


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
    paths, skin, speeds = {}, [], []
    bores = {k: d for group, options in cfg["sizes"].items()
             for k, d in options["options"][row["choices"]["duct." + group]].items()}
    for uid, seg in cfg["segments"].items():
        duct = elements[uid]
        inlet, = (p for p in duct["ports"] if p["direction"] == "in")
        outlet, = (p for p in duct["ports"] if p["direction"] == "out")
        d = inlet["size_m"][0]
        near(d, bores[uid], "selected bore")
        near(outlet["size_m"][0], d, "outlet bore")
        length = math.dist(inlet["origin_m"], outlet["origin_m"])
        skin.append(math.pi * d * length)
        v = 4 * inlet["flow_l_s"] / (1000 * math.pi * d * d)
        speeds.append(v)
        paths[outlet["peers"][0][0]] = (inlet["peers"][0][0], length, d, v, seg)
    metrics = row["metrics"]
    near(max(speeds), metrics["peak_velocity_m_s"], "maximum velocity")
    near(math.fsum(skin), metrics["duct_surface_m2"], "duct skin")
    control = cfg["fan"]["controls"][row["choices"]["fan_control"]]
    flow = sum(cfg["brief"]["branches"][0]["terminal_duties_l_s"].values()) / 1000

    def pressure(ratio, multiplier):
        pressures = []
        for end, required in cfg["terminal_pa"].items():
            for _ in range(len(paths)):
                if end not in paths:
                    break
                end, length, d, full, seg = paths[end]
                v = full * ratio
                f = factor(rho * v * d / mu, seg["roughness_m"] / d)
                required += rho * v * v * (seg["minor_k"] * multiplier + f * length / d) / 2
            require(elements[end]["role"] == "equipment", "Unrooted air path")
            pressures.append(required)
        return max(pressures) + control["reserve_pa"]

    nominal = pressure(1, 1)
    near(nominal, metrics["fan_pressure_pa"], "critical pressure")
    near(nominal * flow / cfg["fan"]["efficiency"], metrics["fan_design_w"], "design fan power")
    near(cfg["fan"]["available_pa"] - nominal, metrics["pressure_margin_pa"], "pressure margin")
    if spec["evaluator"] == "coupled":
        return
    results = []
    for scenario in [cfg["fan"], *cfg.get("stress", {}).values()]:
        def duty(ratio):
            return nominal if control["mode"] == "fixed" else pressure(ratio, scenario.get("minor_k_multiplier", 1))

        energy = sum(duty(b["fraction"]) * b["fraction"] * flow * b["hours"] / 1000
                     for b in cfg["operation"].values()) / scenario["efficiency"]
        results.append((energy, scenario["available_pa"] - duty(1), duty(1) * flow / scenario["efficiency"]))
    near(results[0][0], metrics["fan_bin_kwh"], "operating energy")
    if "stress" in cfg:
        limits = ("worst_fan_bin_kwh", "worst_pressure_margin_pa", "worst_fan_design_w")
        for i, key in enumerate(limits):
            near((min if i == 1 else max)(p[i] for p in results), metrics[key], key)


class Shared:
    """Audit physical jobs once and the joins for every logical combination."""

    def __init__(self, root, spec, report):
        self.root, self.spec, self.report = root, spec, report
        self.catalogue = read(root / "factorization.json")
        self.air, self.years, self.lights = {}, {}, {}
        require(set(self.catalogue["assignments"]) == {r["id"] for r in report["candidates"]},
                "Incomplete assignments")

    def trial(self, row):
        x, metrics = row["choices"], row["metrics"]
        pair = self.catalogue["assignments"][row["id"]]
        a, y = pair["air"], pair["annual"]
        task = self.catalogue["annual"][y]
        supply = self.root / "air" / a
        folder = self.root / "annual" / y
        system = {k: v for k, v in x.items() if k.startswith("duct.") or k == "fan_control"}
        if a not in self.air:
            air(supply, self.spec, row)
            self.air[a] = system, read(supply / "pressure.json")
        selected, network = self.air[a]
        require(system == selected, "Air assignment changed")
        if y not in self.years:
            annual(folder, metrics, residential=False)
            source = read(folder / "source.json")
            with (self.root / "air" / task["air"] / "model.ifc").open("rb") as f:
                require(hashlib.file_digest(f, "sha256").hexdigest() == source["geometry_source"]["ifc_sha256"],
                        "Different representative IFC")
            require(task["controls"] == source["choices"], "Different representative controls")
            self.years[y] = source, read(folder / "result.json")
        source, year = self.years[y]
        building = source["project"]["building"]
        fan = building["operation"]["ventilation"]
        require(fan["fan_pressure_rise_pa"] == task["rise_pa"] == metrics["fan_pressure_pa"]
                and fan["fan_total_efficiency"] == self.spec["air"]["fan"]["efficiency"],
                "Different annual fan inputs")
        for key, field in (("heating", "heating_setpoint_c"), ("cooling", "cooling_setpoint_c"),
                           ("lighting", "baseline_lighting_w_m2")):
            require(building[field] == source["configuration"]["options"][key][x[key]],
                    "Different annual operating conditions")
        light = dict(metrics={}, failures=[])
        if "optics" in self.report["inputs"]:
            layout = x["lighting"]
            if layout not in self.lights:
                n = self.report["variables"]["lighting"].index(layout) + 1
                optics_dir = self.root / "lighting" / f"L{n:03d}"
                optics(optics_dir, metrics)
                self.lights[layout] = read(optics_dir / "summary.json")
            light = self.lights[layout]
            require(building["baseline_lighting_w_m2"] == light["metrics"]["lighting_density_w_m2"],
                    "Lighting load differs from optical result")
        require(metrics == network["metrics"] | year["metrics"] | light["metrics"], "Different shared metrics")
        if row["id"] in (self.report["baseline_id"], self.report["selected_id"]):
            direct = self.root / row["id"]
            air(direct, self.spec, row)
            annual(direct / "annual", metrics, residential=False)
            require(read(direct / "annual/result.json")["metrics"] == year["metrics"],
                    "Direct native result disagrees with shared annual request")
        return network["failures"] + year["failures"] + light["failures"]

    def verify(self):
        counts = dict(joint_trials=len(self.report["candidates"]), air_designs=len(self.air),
                      air_passing=sum(not v["failures"] for _, v in self.air.values()),
                      annual_requests=len(self.years), optical_layouts=len(self.lights))
        require(counts == self.catalogue["counts"], "Incorrect numbers of shared jobs")
        require(set(self.years) == set(self.catalogue["annual"]), "Unreferenced annual jobs")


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
    require(report["baseline_id"] == cases[0]["id"], "Unexpected baseline")
    goals = spec["policy"]["objectives"]
    shared = Shared(root, spec, report) if spec["policy"]["search"]["method"] == "factored" else None
    feasible = {}
    for i, row in enumerate(cases, 1):
        require(row["id"] == f"C{i:05d}", "Unexpected trial identity")
        folder = root / row["id"]
        require(set(row["choices"]) == set(domain) and all(
            row["choices"][k] in values for k, values in domain.items()), "Off-grid candidate")
        m = row["metrics"]
        if not shared and "fan_pressure_pa" in m:
            air(folder, spec, row)
        if not shared and "electricity_kwh" in m:
            residential = spec["evaluator"] == "roomair"
            target = {"roomair": "base", "annual": ".", "coupled": "annual"}[spec["evaluator"]]
            annual(folder / target, m, residential=residential)
        if not shared and "minimum_lux" in m:
            n = domain["lighting"].index(row["choices"]["lighting"]) + 1
            optics(root / "lighting" / f"L{n:03d}", m)
        require(row["feasible"] == (not row["failures"]), "Inconsistent feasible flag")
        violations = []
        for j, c in enumerate(spec["policy"]["constraints"]):
            x = m[c["metric"]]
            if not (x >= c["value"] if c["op"] == ">=" else x <= c["value"]):
                violations.append(f"constraint[{j}] {c['metric']} {c['op']} {c['value']} {c['unit']}")
        if violations:
            require(row["failures"][-len(violations):] == violations, "Unreported policy failure")
        if shared:
            require(shared.trial(row) + violations == row["failures"], "Mismatched shared checks")
        if spec["evaluator"] == "roomair":
            expected = dwelling(folder, row, report["inputs"]) + violations
            require(expected == row["failures"], "Incorrect dwelling exclusion")
        signed = [m[k] if g["sense"] == "min" else -m[k] for k, g in goals.items()]
        near(math.fsum(v * g["weight"] / g["scale"] for v, g in zip(signed, goals.values(), strict=True)),
             row["score"], "weighted score")
        if row["feasible"]:
            feasible[row["id"]] = signed
    if shared:
        shared.verify()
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
    best = next((r for r in cases if r["id"] == report["selected_id"]), None)
    changes = {k: v - cases[0]["metrics"][k] for k, v in best["metrics"].items()} if best else None
    require(changes == report["selected_minus_baseline"], "Wrong selected versus baseline comparison")
    return dict(example=root.name, trials=len(cases), feasible=len(feasible), front=len(front),
                selected=report["selected_id"], complete=report["search_complete"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("problem", type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.root, args.problem)))
