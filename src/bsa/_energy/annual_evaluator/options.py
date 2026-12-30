"""Finite, source-labelled design choices with optional measured space binding."""

import copy
import json

from .. import annual_energy
from ..readback.model import identifier, number
from .binding import resolve

SCHEMA = "bsa.annual-evaluator/1"
FIELDS = {
    "lighting": "baseline_lighting_w_m2",
    "heating": "heating_setpoint_c",
    "cooling": "cooling_setpoint_c",
}
FIELDS_REQUIRED = {"schema", "source", "project", "options", "baseline", "occupied_band_c"}


def prepare(config, model):
    if (
        not isinstance(config, dict)
        or config.get("schema") != SCHEMA
        or set(config) != FIELDS_REQUIRED | ({"binding"} if model is not None else set())
    ):
        raise ValueError("Expected a sourced annual evaluator with a binding only for a selected model")
    identifier(config["source"], "annual choice source")
    json.dumps(config, allow_nan=False)
    project = copy.deepcopy(config["project"])
    if (
        not isinstance(project, dict)
        or not isinstance(project.get("building"), dict)
        or project.get("model") != annual_energy.MULTIZONE_MODEL
    ):
        raise ValueError("Expected a multizone annual project")
    binding = resolve(project, config["binding"], model) if model is not None else None
    annual_energy.validate(project)
    building = project["building"]
    if not {"operation", "hvac"} <= building.keys():
        raise ValueError("Explicit weekly operation and finite PTAC equipment required")
    operation = building["operation"]
    if operation["people"]["people_per_m2"] <= 0 or not any(
        map(max, operation["people"]["weekly_fraction"].values())
    ):
        raise ValueError("The occupied-temperature objective requires a nonzero occupancy profile")
    band = config["occupied_band_c"]
    if not isinstance(band, list) or len(band) != 2 or number(band[0]) >= number(band[1]):
        raise ValueError("Expected an independent occupied temperature band")
    options = config["options"]
    base = config["baseline"]
    if not all(isinstance(v, dict) and v.keys() == FIELDS.keys() for v in (options, base)):
        raise ValueError("Provide lighting, heating and cooling choices with a baseline")
    for key, field in FIELDS.items():
        values = options[key]
        if not isinstance(values, dict) or not values or identifier(base[key]) not in values:
            raise ValueError("Invalid baseline or design choices for " + key)
        for name, value in values.items():
            identifier(name, "annual option")
            if key == "lighting" and isinstance(value, dict):
                if value.keys() != {s["id"] for s in building["spaces"]} or any(
                    number(density) < 0 for density in value.values()
                ):
                    raise ValueError("Declare nonnegative lighting density for each room")
                continue
            number(value)
            if key == "lighting" and value < 0 or key != "lighting" and not -50 <= value <= 60:
                raise ValueError("Invalid design choice for " + key)
        if values[base[key]] != building[field]:
            raise ValueError("Baseline differs from the declared project for " + key)
    if max(options["heating"].values()) >= min(options["cooling"].values()):
        raise ValueError("All thermostat combinations need a positive deadband")
    return project, binding


def project_for(project, options, candidate):
    if (
        not isinstance(candidate, dict)
        or candidate.keys() != FIELDS.keys()
        or any(not isinstance(value, str) or value not in options[key] for key, value in candidate.items())
    ):
        raise ValueError("Select exactly one declared option per variable")
    resolved = copy.deepcopy(project)
    building = resolved["building"]
    for key, field in FIELDS.items():
        building[field] = options[key][candidate[key]]
    # One annual run per candidate. No second lighting alternative is run here.
    building["variant_lighting_w_m2"] = building["baseline_lighting_w_m2"]
    return annual_energy.validate(resolved)
