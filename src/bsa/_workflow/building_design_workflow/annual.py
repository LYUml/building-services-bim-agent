"""Recover every eligible air and lighting decision, including non-front alternatives."""

from math import isclose

from bsa.readback.codec import load_json
from bsa.system_design import takeoff, thermal_input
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


def generate(records, saved, book, power):
    domain, op = records.domain, records.operation
    config, grid = domain.config, domain.grid
    fixtures = load_json(records.root / "lighting/reservations.json") if "lighting" in op else {}
    pool = Catalogue("air", config)
    pool.levels["A"] = dict(site=records.site, routes=domain.routes)
    profiles = {}
    for row in saved["candidates"]:
        if not row["feasible"]:
            continue
        uid, choices, metrics = row["id"], row["choices"], row["metrics"]
        route = choices["layout"]
        name = choices.get("lighting", "") if fixtures else ""
        geometry = route + ("-" + name if name else "")
        trees, cases = domain.assemble(choices)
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
        job = records.job(row, trees, cases)
        check = account(config, trees, cases, choices, len(lamps))
        check["metrics"].update(records.index["results"][job]["metrics"])
        thermal_input.check_fan_meter(check["metrics"]["fan_design_w"], records.scheduled_hours,
                                      check["metrics"]["ventilation_fan_kwh"])
        _match(takeoff.price(domain.book, check)["metrics"], metrics, uid)
        if job not in profiles:
            profiles[job] = records.profile(job, power.config["hardware"])
        failures = profiles[job].gate(power.demand)
        pool.add(book, uid, geometry, choices, metrics, cases, check["bill"], failures, job)
    return pool, profiles
