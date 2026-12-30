"""Finite design choices tied to a single source-labelled room-air brief."""

import copy
import hashlib
import json

from bsa.readback.model import identifier, number

from .. import design, intake
from . import zones

SCHEMA = "bsa.roomair-options/1"
NAMES = {"heating", "cooling", "equipment"}
BRIEF = {
    "scope",
    "origin",
    "kinds",
    "loads",
    "devices",
    "equipment_columns",
    "tmra",
    "tmra_columns",
    "limits",
    "simulation",
    "references",
    "cooling_speeds_lps",
}


def canonical_hash(brief):
    text = json.dumps(brief, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def _brief(data):
    if not isinstance(data, dict) or set(data) != BRIEF:
        raise ValueError("Expected one sourced ducted room-air benchmark brief")
    for key in ("origin", "scope"):
        identifier(data[key])
    if not isinstance(data["kinds"], list) or not data["kinds"]:
        raise ValueError("Define served room kinds")
    for name in data["kinds"]:
        identifier(name)
    for key in ("loads", "limits"):
        for value in data[key].values():
            number(value)
    sim = data["simulation"]
    for name, value in sim.items():
        if name in ("station", "notes", "epw_sha256"):
            identifier(value)
        elif name == "awake_hours":
            if (
                not isinstance(value, list)
                or not value
                or any(type(t) is not int or not 1 <= t <= 24 for t in value)
                or len(value) != len(set(value))
            ):
                raise ValueError("Unique awake hour endings 1 through 24 required")
        else:
            number(value)
    if not (
        0 < sim["comfort_fraction"] <= 1
        and sim["unmet_h_limit"] >= 0
        and 0 < sim["pmv_limit"] <= 2
        and 0 < sim["ppd_limit"] <= 100
    ):
        raise ValueError("Invalid room comfort or unmet time criterion")
    for row in data["devices"]:
        if not isinstance(row, list) or len(row) != 9:
            raise ValueError("Expected nine equipment fields")
        identifier(row[0])
        identifier(row[1])
        for value in row[2:]:
            number(value, positive=True)
    design.validate(data)


def validate(config):
    if (
        not isinstance(config, dict)
        or config.get("schema") != SCHEMA
        or set(config) - zones.GROUP_FIELDS - {"group_options", "outdoor_air"}
        != {"schema", "source", "brief", "brief_sha256", "options", "baseline", "warning_policy"}
    ):
        raise ValueError("Expected explicit room-air optimization options")
    identifier(config["source"], "room-air design source")
    if config["warning_policy"] not in ("review", "require_valid_coil_ranges"):
        raise ValueError("Declare how to treat out-of-range equipment warnings")
    base, options, brief = config["baseline"], config["options"], config["brief"]
    if canonical_hash(brief) != config["brief_sha256"]:
        raise ValueError("The room-air brief has changed")
    _brief(brief)
    if "outdoor_air" in config:
        intake.validate(config["outdoor_air"])
    if not all(isinstance(d, dict) and set(d) == NAMES for d in (base, options)):
        raise ValueError("Provide heating, cooling and equipment choices")
    expected = dict(heating=brief["loads"]["heat_c"], cooling=brief["loads"]["cool_c"], equipment=0)
    for name, values in options.items():
        if not isinstance(values, dict) or not values or identifier(base[name]) not in values:
            raise ValueError("Expected finite choices and a matching baseline")
        for key, value in values.items():
            identifier(key, "option ID")
            if name == "equipment":
                if type(value) is not int or not 0 <= value < len(brief["devices"]):
                    raise ValueError("Invalid equipment rank")
            elif not -50 <= number(value) <= 60:
                raise ValueError("Invalid thermostat")
        if values[base[name]] != expected[name] or len(set(values.values())) != len(values):
            raise ValueError("Use unique choices and the original brief baseline")
    if max(options["heating"].values()) >= min(options["cooling"].values()):
        raise ValueError("Heating and cooling choices must leave a deadband")
    if "group_options" in config:
        zones.available(config)


def resolve(config, candidate):
    options = zones.available(config)
    if (
        not isinstance(candidate, dict)
        or set(candidate) != set(options)
        or any(not isinstance(k, str) or k not in options[n] for n, k in candidate.items())
    ):
        raise ValueError("Select one declared option per variable")
    brief = copy.deepcopy(config["brief"])
    for name, parameter in zones.SETPOINTS.items():
        if name in options:
            brief["loads"][parameter] = options[name][candidate[name]]
    brief["simulation"]["verify_setpoints"] = True
    design.validate(brief)
    zones.bind(config, candidate, brief)
    if "outdoor_air" in config:
        brief["_intake"] = copy.deepcopy(config["outdoor_air"])
    return brief, options["equipment"][candidate["equipment"]]
