"""A generated physical design catalogue with shared supply-tree calculations."""

from itertools import product
from math import fsum, isclose

from bsa.lifecycle import PriceBook
from bsa.optimization.policy import DISTRIBUTION_LIMIT, keys, validate
from bsa.service_routes import generate
from bsa.service_routes.grid import Grid
from . import pressure, spec, takeoff


def _layout(layouts, rule):
    def priority(uid):
        q = layouts[uid]["quantities"]
        group = {"shortest_axis": 0, "fewest_sources": 1, "most_sources": -1}[rule]
        return group * q["sources"], round(q["axis_length_m"], 9), q["elbows"], uid

    return min(layouts, key=priority)


def _compact(result):
    """Keep enough information for assembly, without duplicating every pressure ledger."""
    return dict(result,
                design={k: v for k, v in result["design"].items() if k != "network_at_budget"},
                bins={k: dict(fan_w=v["fan_w"], kwh=v["kwh"]) for k, v in result["bins"].items()})


def _calculate_tree(grid, config, tree, sizing, fan, control):
    sections = pressure.section_ids(config, tree, sizing)
    return pressure.evaluate(grid, config, tree, sections, fan, control)


def _batch(payload):
    site, config, options, trees = payload
    grid = Grid(site)
    return {(uid, *item): _compact(_calculate_tree(grid, config, tree, *item))
            for uid, tree in trees for item in options}


class Domain:
    """Endpoints and path sharing vary by layout. All disciplines use the same assignment."""

    exact_limit = DISTRIBUTION_LIMIT

    def __init__(self, problem, site, *, annual=None):
        self.grid = Grid(site)
        if self.grid.duty_key != "flow_l_s":
            raise ValueError("Air distribution requires volumetric room duties")
        self.config = problem["distribution"]
        self.book = PriceBook(problem["prices"])
        spec.check(self.config, site, self.book)
        self.routes = generate(site, problem["routing"])
        self.layouts = self.routes["layouts"]
        self.trees = self.routes["trees"]
        self.variables = dict(layout=list(self.layouts), sizing=sorted(self.config["sizing"]),
                              fan=sorted(self.config["fans"]), control=sorted(self.config["controls"]))
        self.baseline = {k: self.config["baseline"][k] for k in ("sizing", "fan", "control")}
        if self.layouts:
            self.baseline["layout"] = _layout(self.layouts, self.config["baseline"]["layout_rule"])
        self.units = takeoff.units(self.book)
        self.annual = annual
        if annual:
            if self.units.keys() & (annual.units.keys() - {"electricity_kwh", "peak_electric_kw"}):
                raise ValueError("Annual and distribution units overlap")
            if self.variables.keys() & annual.variables.keys():
                raise ValueError("Annual and distribution decision names overlap")
            self.units.update(annual.units)
            self.variables.update(annual.variables)
            self.baseline.update(annual.baseline)
        elif self.config["operation"]["method"] != "bins":
            raise ValueError("Supply annual thermal configuration and host inputs")
        self.cache = {}
        if problem["policy"]["search"]["method"] not in ("exact", "adaptive"):
            raise ValueError("Choose exact or adaptive search on generated distribution designs")
        if self.layouts:
            validate(problem["policy"], self)
        else:
            from types import SimpleNamespace

            # Validate a policy even if no physical rows are generated.
            sample = SimpleNamespace(variables={k: [v[0]] if v else ["unroutable"]
                                               for k, v in self.variables.items()},
                                     units=self.units, exact_limit=self.exact_limit)
            sample.baseline = {k: v[0] for k, v in sample.variables.items()}
            validate(problem["policy"], sample)

    def prepare(self, workers):
        """Compute each source tree and equipment combination once in bounded jobs."""
        if workers == 1 or not self.trees:
            return
        from concurrent.futures import ProcessPoolExecutor
        from multiprocessing import get_context

        combinations = list(product(*(self.variables[k] for k in ("sizing", "fan", "control"))))
        pairs = list(self.trees.items())
        size = max(1, (len(pairs) + workers * 2 - 1) // (workers * 2))
        jobs = ((self.grid.site, self.config, combinations, pairs[i:i + size])
                for i in range(0, len(pairs), size))
        with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
            for values in pool.map(_batch, jobs):
                self.cache.update(values)

    def assemble(self, choices, *, detail=False):
        keys(choices, self.variables, "system candidate")
        ids = self.layouts[choices["layout"]]["trees"]
        trees = [self.trees[uid] for uid in ids]
        options = tuple(choices[k] for k in ("sizing", "fan", "control"))
        cases = []
        for uid in ids:
            key = (uid, *options)
            if detail:
                cases.append(_calculate_tree(self.grid, self.config, self.trees[uid], *options))
            else:
                if key not in self.cache:
                    self.cache[key] = _compact(_calculate_tree(self.grid, self.config, self.trees[uid], *options))
                cases.append(self.cache[key])
        return trees, cases

    def combine(self, choices, trees, cases, *, detail=False):
        result = takeoff.design(self.config, trees, cases)
        if not isclose(result["metrics"]["flow_l_s"], fsum(self.grid.demand.values()), abs_tol=1e-8):
            raise ValueError("The assembled supply does not serve the complete room schedule")
        if self.annual:
            self.annual.apply(choices, trees, cases, result)
        return takeoff.price(self.book, result, detail=detail)

    def evaluate(self, choices):
        return self.combine(choices, *self.assemble(choices))
