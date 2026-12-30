"""Generate, size and price independent water and power networks before crossing them."""

from itertools import product
from math import fsum

from bsa import radial_design, service_routes, water_branches
from bsa.service_routes.geometry import asset
from bsa.service_routes.grid import Grid
from bsa.system_design.takeoff import line
from . import spatial
from .catalogue import Catalogue, Layout


def _bill(service, tree, case):
    water = service == "water"
    prefix = "W-" if water else "E-"
    for node, item in sorted(tree["nodes"].items()):
        part = prefix + asset(node, item)
        role = item["kind"]
        yield line(part, service + "." + ("entry" if role == "source" else role))
        if role == "source" and water:
            yield line(part, "water." + case["supply"])
    for run, s in zip(tree["runs"], case["segments"], strict=True):
        rate = "water.pipe." if water else "power.cable."
        yield line(s["id"], rate + s["section"], s["length_m"], "m")
        if not water and tree["nodes"][run["a"]]["kind"] in ("source", "tee"):
            # An outgoing protected circuit starts at the supply or at a
            # distribution point. A change in direction adds no protective device.
            yield line(s["id"], "power.protection")
        for i, cross in enumerate(run["crossings"], 1):
            yield line(f'{s["id"]}-{i}-{cross["opening"]}', service + ".opening")


def calculate(service, data, grid, tree, choices, days, measured=None):
    if service == "power":
        return radial_design.evaluate(grid, tree, data, choices["sizing"], measured=measured)
    return water_branches.evaluate(grid, tree, data, choices["sizing"], choices["supply"],
                                  measured=measured, days=days)


def summary(service, trees, cases):
    bill, segments, errors = [], [], []
    for tree, case in zip(trees, cases, strict=True):
        bill.extend(_bill(service, tree, case))
        segments.extend(case["segments"])
        errors.extend(case["failures"])
    metrics = dict(source_count=len(trees), length_m=fsum(s["length_m"] for s in segments))
    if service == "water":
        metrics.update(
            water_m3=fsum(c["water_m3"] for c in cases),
            flow_l_s=fsum(c["flow_l_s"] for c in cases),
            booster_w=fsum(c["booster_w"] for c in cases),
            electricity_kwh=fsum(c["electricity_kwh"] for c in cases),
            peak_velocity_m_s=max(s["velocity_m_s"] for s in segments),
            min_head_margin_m=min(c["min_head_margin_m"] for c in cases),
        )
    else:
        metrics.update(
            straight_m=fsum(s["straight_m"] for s in segments),
            max_drop_percent=max(c["max_drop_percent"] for c in cases),
            max_feed_a=max(c["full_load_a"] for c in cases),
            design_loss_w=fsum(c["design_loss_w"] for c in cases),
            protected_circuits=sum(r["quantity"] for r in bill if r["rate"] == "power.protection"),
        )
    return metrics, bill, errors


def _same_building(site, air_site, service):
    fields = ("model_sha256", "to_model", "frame")
    if any(site[k] != air_site[k] for k in fields):
        raise ValueError("All systems require the same building and placement frame")
    attrs = ("kind", "loops_m", "height_m", "area_m2")
    def rooms(s):
        return {r["id"]: [r[k] for k in attrs] for r in s["rooms"] + s["transit_rooms"]}
    if rooms(site) != rooms(air_site):
        raise ValueError("Different building spaces across services")
    if service == "power" and {r["id"] for r in site["rooms"]} != {r["id"] for r in air_site["rooms"]}:
        raise ValueError("Cover every annual room with its electrical service")


def generate(service, config, air_site, sites, book, *, days):
    """Routing input identities always come from the same measured model."""
    data = config["hardware"]
    water = service == "water"
    letter = "W" if water else "E"
    pool = Catalogue(service, config)
    options = list(product(sorted(data["sizing"]), sorted(data["supply"]) if water else [None]))
    for i, (h, site) in enumerate(zip(config["levels_m"], sites, strict=True), 1):
        if site["brief"]["layer"] != dict(config["layer"], above_floor_m=h):
            raise ValueError("Routing layer differs from requested height or clearance")
        _same_building(site, air_site, service)
        grid = Grid(site)
        (water_branches if water else radial_design).validate(data, grid)
        if pool.demand and pool.demand != grid.demand:
            raise ValueError("Demand changed between routing levels")
        pool.demand = grid.demand
        routes = service_routes.generate(site, config["routing"])
        layer = letter + str(i)
        pool.levels[layer] = dict(site=site, routes=routes)
        cache = {}
        for key, record in routes["layouts"].items():
            name = layer + "-" + key
            trees = [routes["trees"][k] for k in record["trees"]]
            pool.layouts[name] = Layout(grid, trees, tuple(spatial.network(grid, trees, letter + "-")))
            for option, (sizing, supply) in enumerate(options, 1):
                uid = f"{name}-{option:02d}"
                choices = dict(height_m=h, layout=key, sizing=sizing)
                if water:
                    choices["supply"] = supply
                cases = []
                for k, tree in zip(record["trees"], trees, strict=True):
                    if (k, option) not in cache:
                        cache[k, option] = calculate(service, data, grid, tree, choices, days)
                    cases.append(cache[k, option])
                metrics, bill, errors = summary(service, trees, cases)
                pool.add(book, uid, name, choices, metrics, cases, bill, errors)
    return pool
