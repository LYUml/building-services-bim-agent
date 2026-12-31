"""Recover every eligible air and lighting decision, including non-front alternatives."""

from math import isclose

from bsa.optimization.receipts import _same
from bsa.system_design import takeoff, thermal_input
from bsa.mep_design import spatial
from bsa.mep_design.catalogue import Catalogue, Layout
from . import lighting_records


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


def generate(records, saved, book, power):
    domain, op = records.domain, records.operation
    config, grid = domain.config, domain.grid
    lights = lighting_records.recover(records, saved) if "lighting" in op else None
    pool = Catalogue("air", config)
    pool.levels["A"] = dict(site=records.site, routes=domain.routes)
    profiles = {}
    for row in saved["candidates"]:
        if not row["feasible"]:
            continue
        uid, choices, metrics = row["id"], row["choices"], row["metrics"]
        route = choices["layout"]
        name = choices["lighting"] if lights else ""
        geometry = route + ("-" + name if name else "")
        trees, cases = domain.assemble(choices)
        if geometry not in pool.layouts:
            boxes = tuple(spatial.network(grid, trees, ""))
            lamps = []
            if lights:
                lamps = lights.reservations[name]["items"]
                boxes += tuple(spatial.lighting(lamps, op["lighting"]["size_m"]))
            pool.layouts[geometry] = Layout(grid, trees, boxes, lamps)
        lamps = pool.layouts[geometry].fixtures
        job = records.job(row, trees, cases)
        check = account(config, trees, cases, choices, len(lamps))
        if lights:
            lights.observe(choices, check)
            if check["failures"]:
                raise ValueError(f"Admitted lighting failed at {uid}: {check['failures'][0]}")
            _same({k: metrics[k] for k in lights.units}, lights.results[name]["metrics"], "lighting at " + uid)
        check["metrics"].update(records.index["results"][job]["metrics"])
        thermal_input.check_fan_meter(check["metrics"]["fan_design_w"], records.scheduled_hours,
                                      check["metrics"]["ventilation_fan_kwh"])
        _match(takeoff.price(domain.book, check)["metrics"], metrics, uid)
        if job not in profiles:
            profiles[job] = records.profile(job, power.config["hardware"])
        failures = profiles[job].gate(power.demand)
        pool.add(book, uid, geometry, choices, metrics, cases, check["bill"], failures, job)
    return pool, profiles
