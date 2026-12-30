"""Recover every eligible air and lighting decision, including non-front alternatives."""

from math import isclose
import re

from bsa import routing_site, service_routes
from bsa.lifecycle import PriceBook
from bsa.radial_design.profiles import annual
from bsa.readback.codec import load_json
from bsa.service_routes.grid import Grid
from bsa.source_refs import file_hash
from bsa.system_design import pressure, takeoff, thermal_input
from bsa.mep_design import spatial
from bsa.mep_design.catalogue import Catalogue, Layout


def _match(expected, actual, label):
    for k, value in expected.items():
        if k not in actual or not isclose(actual[k], value, abs_tol=1e-7, rel_tol=1e-9):
            raise ValueError(f"{label} disagrees with the original study at {k}")


def account(config, trees, cases, choices, lighting_count):
    result = takeoff.design(config, trees, cases)
    operation = config["operation"]
    for name, options in operation["option_items"].items():
        result["bill"].extend(options[choices[name]])
    if "lighting" in operation:
        result["bill"].append(takeoff.line("lighting-" + choices["lighting"],
                                           operation["lighting"]["rate"], lighting_count))
    if result["failures"]:
        raise ValueError("Admitted air design failed a physical check")
    return result


def _job(index, config, grid, trees, cases, row):
    job = index["assignments"][row["id"]]
    if not isinstance(job, str) or not re.fullmatch(r"E[0-9]+", job):
        raise ValueError("Invalid annual job identity")
    inputs = index["requests"][job]
    duty = thermal_input.command(config, grid.rooms, trees, cases)
    settings = {k: v for k, v in row["choices"].items() if k not in ("layout", "fan", "control", "sizing")}
    alias = index.get("identical_annual_lighting_density")
    if alias:
        settings["lighting"] = alias[settings["lighting"]]
    if inputs != dict(choices=settings, zones=duty) or index["results"][job]["failures"]:
        raise ValueError("Annual job settings or fan commands disagree with " + row["id"])
    _match(index["results"][job]["metrics"], row["metrics"], job)
    return job


def _profile(root, index, job, operation, power):
    folder = root / "annual" / job
    result = load_json(folder / "result.json")
    origin = index["results"][job]
    if file_hash(folder / "source.json") != origin["source_sha256"] or result["failures"]:
        raise ValueError("Changed annual evidence " + job)
    _match(origin["metrics"], result["metrics"], job)
    return annual(folder / "eplusout.sql", operation["zones"], result["metrics"], power)


def generate(root, model, saved, problem, book, power):
    config = problem["distribution"]
    op = config["operation"]
    if op["method"] != "annual" or problem["site"]["model"]["adapter"] != "ifc":
        raise ValueError("Expected an annual IFC study with measured zone electrical meters")
    site = load_json(root / "site.json")
    routing_site.verify(problem["site"], model=model, site=site)
    grid = Grid(site)
    routes = service_routes.generate(site, problem["routing"])
    if routes != load_json(root / "routes.json"):
        raise ValueError("Regenerated source, terminal or route catalogue differs")
    index = load_json(root / "simulations.json")
    if index["supply_fan_in_facility_meter"] is not True:
        raise ValueError("Annual facility meter must include supply fan power")
    fixtures = load_json(root / "lighting/reservations.json") if "lighting" in op else {}
    previous = PriceBook(problem["prices"])
    pool = Catalogue("air", config)
    pool.levels["A"] = dict(site=site, routes=routes)
    profiles, cache = {}, {}
    for row in saved["candidates"]:
        if not row["feasible"]:
            continue
        uid, choices, metrics = row["id"], row["choices"], row["metrics"]
        route = choices["layout"]
        name = choices.get("lighting", "") if fixtures else ""
        geometry = route + ("-" + name if name else "")
        ids = routes["layouts"][route]["trees"]
        trees = [routes["trees"][k] for k in ids]
        if geometry not in pool.layouts:
            boxes = tuple(spatial.network(grid, trees, ""))
            lamps = []
            if "lighting" in op:
                if fixtures[name]["failures"]:
                    raise ValueError("Admitted lighting has an unresolved conflict")
                lamps = fixtures[name]["items"]
                boxes += tuple(spatial.lighting(lamps, op["lighting"]["size_m"]))
            pool.layouts[geometry] = Layout(grid, trees, boxes, lamps)
        lamps = pool.layouts[geometry].fixtures
        if "lighting" in op and metrics["luminaire_count"] != len(lamps):
            raise ValueError("Fixture count differs from annual lighting choice")
        cases = []
        for tree_id, tree in zip(ids, trees, strict=True):
            key = (tree_id, choices["sizing"], choices["fan"], choices["control"])
            if key not in cache:
                codes = pressure.section_ids(config, tree, choices["sizing"])
                cache[key] = pressure.evaluate(grid, config, tree, codes, choices["fan"], choices["control"])
            cases.append(cache[key])
        job = _job(index, config, grid, trees, cases, row)
        if job not in profiles:
            profiles[job] = _profile(root, index, job, op, power.config["hardware"])
        check = account(config, trees, cases, choices, len(lamps))
        check["metrics"].update(index["results"][job]["metrics"])
        _match(takeoff.price(previous, check)["metrics"], metrics, uid)
        failures = profiles[job].gate(power.demand)
        pool.add(book, uid, geometry, choices, metrics, cases, check["bill"], failures, job)
    if len(profiles) and len({len(v.facility_w) for v in profiles.values()}) != 1:
        raise ValueError("Annual evidence covers different operating periods")
    return pool, profiles
