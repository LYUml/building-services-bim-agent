"""Issue distinct decisions and recompute quantities, power and lifetime costs from disk."""

from math import fsum, isclose

from bsa import services_model
from bsa.mep_design import review, services
from bsa.system_design import evidence, pressure, thermal_input
from bsa.water_branches.native import replay
from . import annual


def _check(value, target, name):
    if not isclose(value, target, abs_tol=1e-7, rel_tol=1e-9):
        raise ValueError(f"Reopened building changed {name}")


def _air(pool, variant, layout, measured):
    config = pool.config
    choice = variant.choices
    grid, trees = layout.grid, layout.trees
    cases = [pressure.evaluate(grid, config, t, pressure.section_ids(config, t, choice["sizing"]),
                               choice["fan"], choice["control"], measured=measured) for t in trees]
    if (thermal_input.command(config, grid.rooms, trees, cases)
            != thermal_input.command(config, grid.rooms, trees, variant.cases)):
        raise ValueError("Reopened duct duty no longer matches the annual simulations")
    result = annual.account(config, trees, cases, choice, len(layout.fixtures))
    annual._match(result["metrics"], variant.metrics, variant.uid)
    return result["bill"], cases


def _utility(pool, variant, layout, measured, days):
    data = pool.config["hardware"]
    cases = [services.calculate(pool.service, data, layout.grid, t, variant.choices, days, measured)
             for t in layout.trees]
    metrics, bill, errors = services.summary(pool.service, layout.trees, cases)
    if errors:
        raise ValueError("Measured service failed its duty " + str(errors[0]))
    annual._match(metrics, variant.metrics, variant.uid)
    return bill, cases


def _registers(book, row, bill, costs, checks, folder, verify):
    indexed = {(s["asset"], s["rate"]): s for option in (row.pair.air, row.water, row.pair.power)
               for s in option.bill}
    if len(bill) != len(indexed):
        raise ValueError("Changed cost scope after reopening")
    for item in bill:
        reference = indexed[item["asset"], item["rate"]]
        if reference["unit"] != item["unit"]:
            raise ValueError("Changed schedule unit")
        _check(item["quantity"], reference["quantity"], item["asset"])
    for name, result in costs.items():
        _check(result["life_cycle_cost"], row.prices[name], "present cost " + name)
    _check(costs[book.reference]["present"]["installed"], row.capital, "initial capital")
    evidence.record(folder / "costs.json", dict(bill=bill, scenarios=costs), verify)
    evidence.table(folder / "cashflows.csv", (dict(scenario=name, currency=book.currency, **v)
                   for name, case in costs.items() for v in case["cash_flows"]), verify)
    evidence.table(folder / "quantities.csv", evidence._bill_lines(book, bill), verify)
    evidence.record(folder / "network.json", checks, verify)
    for name in ("water", "power"):
        rows = (dict(system=case["segments"][0]["id"].rsplit("-", 1)[0],
                     **dict(s, rooms=" ".join(s["rooms"]))) for case in checks[name] for s in case["segments"])
        evidence.table(folder / (name + ".csv"), rows, verify)


def issue(join, row, folder, *, verify=False):
    pools = (join.air, join.water, join.power)
    variants = (row.pair.air, row.water, row.pair.power)
    layouts, groups = {}, {}
    for pool, variant in zip(pools, variants, strict=True):
        layout = pool.layouts[variant.geometry]
        layouts[pool.service] = layout
        # The search caches compact pressure results. Rebuild full flow evidence
        # only for issued designs, then check again against reopened dimensions.
        cases = _air(pool, variant, layout, None)[1] if pool.service == "air" else variant.cases
        groups[pool.service] = (layout.grid, layout.trees, cases)
    settings = join.air.config["operation"].get("lighting", {})
    lights = [(item, settings["size_m"]) for item in layouts["air"].fixtures]
    dimensions, _, native = services_model.reopen(groups, lights, folder, verify=verify)
    evidence.record(folder / "readback.json", native, verify)
    clearance = review.clearances(layouts, native["geometry"]["reservations"],
                                  join.clear.output["clearance_m"], settings.get("clearance_m"))
    evidence.record(folder / "clearance.json", clearance, verify)
    profile = join.profiles[row.pair.air.job]
    days = len(profile.facility_w) // 24
    bill, air = _air(join.air, row.pair.air, layouts["air"], dimensions["air"])
    pipes, water = _utility(join.water, row.water, layouts["water"], dimensions["water"], days)
    cable, power = _utility(join.power, row.pair.power, layouts["power"], dimensions["power"], days)
    hydraulic = []
    layout = layouts["water"]
    for i, (tree, result) in enumerate(zip(layout.trees, water, strict=True), 1):
        hydraulic.append(replay(layout.grid, tree, join.water.config["hardware"], result,
                                folder / f"water-{i:02d}", verify=verify))
    booster = fsum(c["booster_w"] for c in water)
    volume = fsum(c["water_m3"] for c in water)
    meters = profile.replay([s for c in power for s in c["segments"]], booster_w=booster, booster_hours=join.hours)
    _check(meters["import_peak_kw"], row.peak, "coincident peak")
    _check(meters["import_kwh"], row.kwh, "metered energy")
    _check(meters["cable_loss_kwh"], row.pair.loss, "cable losses")
    costs = join.book.evaluate(bill + pipes + cable, electricity_kwh=meters["import_kwh"],
                               peak_electric_kw=meters["import_peak_kw"], water_m3=volume, detail=True)
    checks = dict(variant=row.record(), air=air, water=water, power=power, epanet=hydraulic,
                  hourly_electrical=meters, design_accepted=False)
    _registers(join.book, row, bill + pipes + cable, costs, checks, folder, verify)
    evidence.table(folder / "air.csv", evidence._schedule(layouts["air"].trees, air), verify)
    return dict(id=row.uid, model=row.uid + "/combined.ifc", schedule=row.uid + "/quantities.csv",
                volumes=native["geometry"]["containment_checks"], contacts=native["counts"]["joints"],
                minimum_gap_m=clearance["cross_service_minimum_m"], epanet_trees=len(hydraulic),
                peak_import_kw=meters["import_peak_kw"], hours=meters["samples"],
                native_evidence=row.uid + "/readback.json")
