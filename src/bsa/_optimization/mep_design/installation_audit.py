"""Check an issued design against its verified source schedules, without reranking."""

from fractions import Fraction
from math import isclose

from bsa.design_inputs import number
from bsa.lifecycle.quotation import Installation, amount, digits
from bsa.service_routes.grid import Grid, TOL

_SERVICES = {"air": ("", "duct."), "power": ("E-", "power.cable."), "water": ("W-", "water.pipe.")}


def _match(value, expected, label):
    if not isclose(number(value, label, positive=True), expected, abs_tol=TOL, rel_tol=0):
        raise ValueError("Inconsistent scheduled geometry for " + label)


def _face(grid, node, part, axis):
    kind = part["kind"]
    if kind in ("tee", "elbow") and "connection" not in part:
        return amount(grid.diameter) / 2, False
    if kind not in ("source", "terminal"):
        raise ValueError("Unknown station type")
    connection = part["connection"]
    choices = grid.sources if kind == "source" else grid.terminals
    if connection != choices[connection["id"]] or connection["node"] != node:
        raise ValueError("Station differs from the original connection")
    width = grid.site["brief"]["connections"][kind + "_box_m"][axis]
    _match(connection["box_max_m"][axis] - connection["box_min_m"][axis], width, node)
    return amount(width) / 2, True


def _length(grid, tree, run, cable):
    a, b = run["a"], run["b"]
    x, y = grid.xyz[a], grid.xyz[b]
    axis = grid.axis(a, b)
    if any(p != q for i, (p, q) in enumerate(zip(x, y, strict=True)) if i != axis):
        raise ValueError("Expected a level orthogonal run")
    gross = abs(amount(x[axis]) - amount(y[axis]))
    straight = quoted = gross
    for node in (a, b):
        half, connection = _face(grid, node, tree["nodes"][node], axis)
        straight -= half
        # Cable continues to the centre of each intermediate box.
        if not cable or connection:
            quoted -= half
    if straight <= 0:
        raise ValueError("No straight available between faces")
    _match(run["axis_length_m"], gross, "station spacing")
    _match(run["length_m"], straight, "face spacing")
    return quoted


def _runs(service, grid, trees, cases):
    prefix, rate = _SERVICES[service]
    for tree, case in zip(trees, cases, strict=True):
        if case["failures"]:
            raise ValueError("Failed engineering duty for " + service)
        for i, (run, segment) in enumerate(zip(tree["runs"], case["segments"], strict=True), 1):
            mark = f'{prefix}{tree["source"]}-D{i:03d}'
            if segment["id"] != mark:
                raise ValueError("Unexpected segment " + mark)
            length = _length(grid, tree, run, service == "power")
            _match(segment["length_m"], length, mark)
            yield (mark, rate + segment["section"]), length


def _comparison(limit, ordered, schedule, ledger):
    if limit is None:
        return None
    number(limit, "capital budget", minimum=0)
    return dict(limit=limit, service_sum_within=ordered <= limit,
                schedule_within=schedule <= amount(limit), ledger_within=ledger <= limit)


class Audit:
    """One checked study. Reuse validated routing grids across its issued alternatives."""

    def __init__(self, book, registries, planes):
        self.book = book
        self.prices = Installation(book)
        self.registries = registries
        self.planes = {key: (Grid(site), routes) for key, (site, routes) in planes.items()}

    def check(self, network, costs, *, budget, checks=()):
        variant = network["variant"]
        lengths, installed = {}, {}
        for service in _SERVICES:
            entry = self.registries[service]["variants"][variant[service]]
            choice = entry["choices"]["layout"]
            plane = "A" if service == "air" else entry["geometry"].split("-", 1)[0]
            grid, routes = self.planes[plane]
            if service == "air" and (entry["geometry"].split("-", 1)[0] != choice
                                     or entry["job"] != variant["annual_job"]):
                raise ValueError("Incorrect supply layout or annual job")
            if service != "air" and (entry["geometry"] != plane + "-" + choice or
                                     entry["choices"]["height_m"] != grid.site["brief"]["layer"]["above_floor_m"]):
                raise ValueError("Incorrect service layer")
            trees = [routes["trees"][k] for k in routes["layouts"][choice]["trees"]]
            for key, qty in _runs(service, grid, trees, network[service]):
                if key in lengths:
                    raise ValueError("Duplicate run in station schedule")
                lengths[key] = qty
            installed[service] = number(entry["initial_cost"], service + " capital", minimum=0)
        ordered = (installed["air"] + installed["power"]) + installed["water"]
        if ordered != number(variant["initial_cost"], "joint capital", minimum=0):
            raise ValueError("Service totals differ from the decision")
        bill = costs["bill"]
        quote = self.prices.quote(bill, lengths, detail=True)
        schedule = Fraction(quote["installed"])
        reference = self.book.reference
        ledger = self.book.evaluate(bill, electricity_kwh=0, peak_electric_kw=0,
                                    water_m3=0)[reference]["present"]["installed"]
        if ledger != number(costs["scenarios"][reference]["present"]["installed"], "ledger capital", minimum=0):
            raise ValueError("Ledger differs from the reference bill")
        if not isclose(ledger, ordered, rel_tol=1e-9, abs_tol=1e-7):
            raise ValueError("Reopened bill differs from the installed design")
        checks = tuple(checks)
        if any(v is None for v in checks):
            raise ValueError("Each diagnostic comparison needs a finite limit")
        return dict(schema="bsa.installation-audit/1", id=variant["id"], services=installed,
                    service_sum=ordered, ledger=ledger, schedule=quote, runs=len(lengths),
                    schedule_minus_service_sum=digits(schedule - amount(ordered)),
                    budget=_comparison(budget, ordered, schedule, ledger),
                    checks=[_comparison(v, ordered, schedule, ledger) for v in checks],
                    scope="Independent year-zero check on an issued design. The original decision uses "
                          "the ordered service sum. Recorded station coordinates and declared face widths "
                          "determine scheduled lengths. No reranking or field precision is implied.",
                    design_accepted=False)
