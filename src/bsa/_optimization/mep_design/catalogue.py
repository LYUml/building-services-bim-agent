"""One record per distinct service decision and one reservation per distinct geometry."""

from dataclasses import dataclass, field
from math import fsum

from bsa.design_inputs import identifier, keys, number, table
from bsa.lifecycle import PriceBook


@dataclass
class Layout:
    grid: object
    trees: list
    boxes: tuple
    fixtures: list = field(default_factory=list)


@dataclass
class Variant:
    uid: str
    geometry: str
    choices: dict
    metrics: dict
    cases: list
    bill: list
    present: dict
    installed: float
    job: str = ""

    @property
    def segments(self):
        return [s for c in self.cases for s in c["segments"]]

    def record(self):
        return dict(geometry=self.geometry, choices=self.choices, metrics=self.metrics, job=self.job,
                    asset_pv=self.present, initial_cost=self.installed)


@dataclass
class Catalogue:
    service: str
    config: dict
    layouts: dict = field(default_factory=dict)
    variants: dict = field(default_factory=dict)
    rejected: dict = field(default_factory=dict)
    levels: dict = field(default_factory=dict)
    demand: dict = field(default_factory=dict)

    def add(self, book, uid, geometry, choices, metrics, cases, bill, failures, job=""):
        if uid in self.variants or uid in self.rejected:
            raise ValueError("Duplicate variant " + uid)
        if failures:
            self.rejected[uid] = dict(geometry=geometry, choices=choices, failures=failures)
            return
        costs = book.evaluate(bill, electricity_kwh=0, peak_electric_kw=0, water_m3=0)
        pv = {k: v["life_cycle_cost"] for k, v in costs.items()}
        capital = costs[book.reference]["present"]["installed"]
        self.variants[uid] = Variant(uid, geometry, choices, metrics, cases, bill, pv, capital, job)

    def physical(self):
        used = {item.geometry for item in self.variants.values()}
        return {k: v.boxes for k, v in self.layouts.items() if k in used}

    def counts(self):
        return dict(geometries=len(self.layouts), retained_geometries=len(self.physical()),
                    submitted=len(self.variants) + len(self.rejected), retained=len(self.variants),
                    rejected=len(self.rejected))


def economics(air_book, addendum):
    """Merge disjoint work, retaining the original price date, currency and service period."""
    keys(addendum, ("rates", "source", "scenarios"), "Additional prices")
    extra = table(addendum["rates"], "water and power unit rates")
    if any(not k.startswith(("water.", "power.")) for k in extra) or extra.keys() & air_book["rates"].keys():
        raise ValueError("Keep water, power and air rates distinct")
    plans = keys(addendum["scenarios"], air_book["scenarios"], "Additional economic scenarios")
    merged = {}
    for k, original in air_book["scenarios"].items():
        supplement = keys(plans[k], ("water_per_m3", "real_water_growth", "item_factors"), k)
        adjustments = supplement["item_factors"]
        if (not isinstance(adjustments, dict) or adjustments.keys() - extra.keys()
                or "water_per_m3" in original or "real_water_growth" in original):
            raise ValueError("Duplicate or unbound water and power assumptions")
        merged[k] = dict(original | supplement, item_factors=original["item_factors"] | adjustments)
    return PriceBook(dict(air_book, source=air_book["source"] + " " + identifier(addendum["source"], "basis"),
                          rates=air_book["rates"] | extra, scenarios=merged))


def reduced(brief):
    if not isinstance(brief, dict) or "coordination" not in brief:
        return False
    search = brief["coordination"]
    fields = {"method", "source"}
    if isinstance(search, dict) and "clearance_checks_m" in search:
        fields.add("clearance_checks_m")
        clearance_checks(brief)
    keys(search, fields, "Coordination search")
    if search["method"] != "strict_dominance":
        raise ValueError("Unsupported coordination search")
    identifier(search["source"], "coordination search basis")
    return True


def clearance_checks(brief):
    """Keep the design gap fixed. Only additional, more restrictive trials are allowed."""
    values = brief["coordination"]["clearance_checks_m"]
    if not isinstance(values, list) or not 1 <= len(values) <= 16:
        raise ValueError("Specify 1 to 16 clearance checks in metres")
    base = number(brief.get("clearance_m"), "design clearance", minimum=0)
    for value in values:
        if number(value, "trial clearance", positive=True) <= base:
            raise ValueError("Each trial clearance must exceed the design clearance")
    if len(set(values)) != len(values):
        raise ValueError("Repeated trial clearance")
    return sorted(values)


def check(brief):
    required = {"schema", "source", "clearance_m", "operation", "water", "power", "prices", "policy"}
    if reduced(brief):
        required.add("coordination")
    keys(brief, required, "Building design study")
    if brief["schema"] != "bsa.building-design/1":
        raise ValueError("Expected bsa.building-design/1")
    identifier(brief["source"], "study basis")
    number(brief["clearance_m"], "inter-service gap", minimum=0)
    policy = keys(brief["policy"], ("criterion", "electricity_weight", "capital_budget", "source"), "Policy")
    identifier(policy["source"], "decision basis")
    if policy["criterion"] not in ("weighted", "minimax_regret", "electricity", "capital"):
        raise ValueError("Unsupported decision criterion")
    number(policy["electricity_weight"], "additional priority per annual kWh", minimum=0)
    if policy["capital_budget"] is not None:
        number(policy["capital_budget"], "capital budget", minimum=0)
    op = keys(brief["operation"], ("method", "source"), "Operating boundary")
    if op["method"] != "annual_zone_meters":
        raise ValueError("Expected annual_zone_meters")
    identifier(op["source"], "operating basis")
    for k in ("water", "power"):
        service = keys(brief[k], ("service", "connections", "layer", "levels_m", "routing", "hardware"), k)
        levels = service["levels_m"]
        if not isinstance(levels, list) or not levels or "above_floor_m" in service["layer"]:
            raise ValueError("Supply alternative above-floor heights in levels_m only")
        for h in levels:
            number(h, "above-floor height", positive=True)
        if len(set(levels)) != len(levels):
            raise ValueError("Repeated study level")


def total_utility(scenario, kwh, peak_kw, volume):
    """Convert a year's metered quantities to the same basis as the installed assets."""
    s = scenario.spec
    return fsum((scenario.energy_factor * s["electricity_per_kwh"] * kwh,
                 scenario.energy_factor * s["peak_per_kw_year"] * peak_kw,
                 scenario.water_factor * s["water_per_m3"] * volume))
