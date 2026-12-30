"""Supported design variables and physical limits for level supply networks."""

from math import fsum
from re import fullmatch

from bsa.lifecycle import PriceBook
from bsa.lifecycle.inputs import quantities
from bsa.optimization.policy import identifier, keys, number, table


def _coded(mapping, label):
    for name in table(mapping, label):
        if not fullmatch("[A-Za-z][A-Za-z0-9_-]{0,47}", name):
            raise ValueError(f"Use short alphanumeric identifiers for {label}")
    return mapping


def _rates(book, config):
    units = {**{k: "item" for k in ("entry", "terminal", "tee", "elbow", "opening")},
             **{"duct." + k: "m" for k in config["sections"]},
             **{"fan." + k: "item" for k in config["fans"]},
             **{"control." + k: "item" for k in config["controls"]}}
    for k, unit in units.items():
        if k not in book.rates or book.rates[k]["unit"] != unit:
            raise ValueError(f"Missing or incompatible {unit} rate for {k}")
    fixed = config["common_items"]
    if not isinstance(fixed, list):
        raise ValueError("Expected an explicit list of common bill items")
    if fixed:
        quantities(fixed, book.rates)
        if any(row["rate"] in units for row in fixed):
            raise ValueError("Common items cannot repeat route charges")


def _sections(config, site):
    for name, row in _coded(config["sections"], "duct sections").items():
        keys(row, ("inside_m", "outer_m"), name)
        bore = number(row["inside_m"], name, positive=True)
        outer = number(row["outer_m"], name, positive=True)
        if not bore <= outer <= site["max_outer_diameter_m"]:
            raise ValueError(f"{name} exceeds routing envelope or has invalid wall thickness")
        if config["losses"]["roughness_m"] >= 0.05 * bore:
            raise ValueError(f"Unsupported relative roughness for {name}")
    # A schedule is chosen once for the design. Different branches keep
    # different sections. Never clip high flows into an unknown final band.
    duty = fsum(r["flow_l_s"] for r in site["rooms"])
    for name, bands in _coded(config["sizing"], "section schedules").items():
        if not isinstance(bands, list) or not bands:
            raise ValueError("Section schedule needs at least one band")
        flow = bore = 0.0
        for band in bands:
            keys(band, ("through_l_s", "section"), name)
            limit = number(band["through_l_s"], name, positive=True)
            sid = identifier(band["section"], "section key")
            if limit <= flow or sid not in config["sections"] or config["sections"][sid]["inside_m"] < bore:
                raise ValueError("Use increasing flow limits and nondecreasing bores")
            flow = limit
            bore = config["sections"][sid]["inside_m"]
        if flow + 1e-9 < duty:
            raise ValueError(f"Section schedule {name} does not cover the total duty")


def _equipment(config):
    for name, item in _coded(config["fans"], "fan budgets").items():
        keys(item, ("source", "efficiency", "available_pa", "flow_limit_l_s", "input_limit_w"), name)
        identifier(item["source"], "fan duty basis")
        for k in ("efficiency", "available_pa", "flow_limit_l_s", "input_limit_w"):
            number(item[k], name + " " + k, positive=True)
        if item["efficiency"] > 1:
            raise ValueError("Fan total efficiency exceeds unity")
    for name, item in _coded(config["controls"], "pressure controls").items():
        fields = {"source", "mode", "reserve_pa"}
        if "step_pa" in item:
            step = number(item["step_pa"], "command step", positive=True)
            if step < 0.001:
                raise ValueError("Use a command increment of at least 0.001 Pa")
            fields.add("step_pa")
        keys(item, fields, name)
        identifier(item["source"], "pressure control basis")
        number(item["reserve_pa"], "pressure reserve", minimum=0)
        if item["mode"] not in ("fixed", "reset"):
            raise ValueError("Use fixed or reset control")


def check(config, site, book: PriceBook):
    keys(config, ("source", "fluid", "losses", "sections", "sizing", "fans", "controls",
                  "operation", "common_items", "baseline"), "distribution design")
    identifier(config["source"], "distribution design basis")
    for k, v in keys(config["fluid"], ("density_kg_m3", "dynamic_viscosity_pa_s"), "fluid").items():
        number(v, k, positive=True)
    losses = keys(config["losses"], ("source", "entry_k", "elbow_k", "tee_through_k", "tee_turn_k",
                                     "terminal_pa", "upstream_pa", "roughness_m", "max_velocity_m_s"), "losses")
    identifier(losses["source"], "loss basis")
    for k, v in losses.items():
        if k != "source":
            number(v, k, positive=k == "max_velocity_m_s", minimum=0)
    _sections(config, site)
    _equipment(config)
    _rates(book, config)
    op = config["operation"]
    if op["method"] == "bins":
        keys(op, ("source", "method", "bins"), "operating assumptions")
        bins = _coded(op["bins"], "operating bins")
        for name, item in bins.items():
            keys(item, ("fraction", "hours"), name)
            if number(item["fraction"], "flow fraction", positive=True) > 1:
                raise ValueError("Bin flows cannot exceed design")
            number(item["hours"], "hours", positive=True)
        if (fsum(row["hours"] for row in bins.values()) > 8760
                or max(row["fraction"] for row in bins.values()) != 1):
            raise ValueError("Include full design flow and at most 8760 non-overlapping hours")
    elif op["method"] not in ("annual", "roomair"):
        raise ValueError("Expected bins, annual or roomair operating method")
    elif any(c["mode"] != "fixed" or "step_pa" not in c for c in config["controls"].values()):
        raise ValueError("Annual calculations need fixed pressure and a stated command increment")
    identifier(op["source"], "operating basis")
    base = keys(config["baseline"], ("source", "layout_rule", "sizing", "fan", "control"), "reference design")
    identifier(base["source"], "reference basis")
    if base["layout_rule"] not in ("shortest_axis", "fewest_sources", "most_sources"):
        raise ValueError("Unknown layout reference rule")
    for key, options in (("sizing", "sizing"), ("fan", "fans"), ("control", "controls")):
        if identifier(base[key], key) not in config[options]:
            raise ValueError("Missing design baseline option " + key)
