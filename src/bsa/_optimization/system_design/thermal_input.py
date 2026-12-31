"""Bind fan commands to complete zone identities, never to a building-average pressure."""

from copy import deepcopy
from math import isclose

from bsa.lifecycle.inputs import quantities
from bsa.optimization.policy import identifier, keys, number


def check(operation, site, optics):
    fields = {"method", "source", "zones", "max_simulations", "option_items"}
    if operation["method"] == "roomair":
        fields.update({"background_ach", "coordination"})
        if "service_access" in operation:
            from . import maintenance

            fields.add("service_access")
            maintenance.validate(operation["service_access"])
        if operation.get("coordination") not in ("check", "reserve"):
            raise ValueError("Use check or reserve for room air equipment coordination")
        number(operation["background_ach"], "treated room background infiltration", minimum=0)
    if optics:
        fields.add("lighting")
    keys(operation, fields, "annual operation")
    identifier(operation["source"], "annual duty basis")
    count = operation["max_simulations"]
    if type(count) is not int or not 1 <= count <= 50000:
        raise ValueError("Set a limit of 1 to 50000 native annual simulations")
    zones = keys(operation["zones"], {r["id"] for r in site["rooms"]}, "annual room coverage")
    if len({identifier(k, "zone") for k in zones.values()}) != len(zones):
        raise ValueError("Each served room requires its own thermal zone")
    if not isinstance(operation["option_items"], dict):
        raise ValueError("Declare additional bill items for annual options or supply an empty mapping")


def check_items(operation, variables, book):
    for name, options in operation["option_items"].items():
        if name not in variables or name == "lighting" and "lighting" in operation:
            raise ValueError(f"Unknown annual option or duplicate luminaire bill: {name}")
        for rows in keys(options, variables[name], "annual option prices").values():
            if not isinstance(rows, list):
                raise ValueError("Expected a list of option bill items")
            if rows:
                quantities(rows, book.rates)


def office(config, site, operation):
    """Bind the original space solids before any additional MEP has been written."""
    if "binding" in config or site["brief"]["model"]["adapter"] != "ifc":
        raise ValueError("Use an unbound annual template and measured IFC spaces")
    building = config["project"]["building"]
    v = building["operation"]["ventilation"]
    if v["type"] != "Intake" or "fans_by_zone" in v:
        raise ValueError("Supply a common Intake template to be replaced by the air designs")
    config["binding"] = office_binding(building, site, operation)


def office_binding(building, site, operation):
    """Reconstruct zone identities and check room duties, including on archived trials."""
    v = building["operation"]["ventilation"]
    if v["type"] != "Intake":
        raise ValueError("Expected outdoor air from a mechanical Intake")
    source = operation["source"]
    mapping = operation["zones"]
    expected = {r["id"] for r in building["spaces"]}
    if set(mapping.values()) != expected:
        raise ValueError("Air service must cover every annual space")
    rooms = {r["id"]: r for r in site["rooms"]}
    for uid, zone in mapping.items():
        room = rooms[uid]
        flow = room["area_m2"] * v["flow_m3_s_per_m2"] * 1000
        if not isclose(flow, room["flow_l_s"], rel_tol=0, abs_tol=1e-7):
            raise ValueError("Outdoor airflow mismatch for " + zone)
    # Exchange models keep the author's room UID separately from the native IFC GlobalId.
    records = site["scope"]["ifc_products"]
    guids = {v["id"]: k for k, v in records.items() if v["entity"] == "IfcSpace"}
    if set(guids) != set(mapping) or len(guids) != sum(v["entity"] == "IfcSpace" for v in records.values()):
        raise ValueError("Require one measured IFC space identity per thermal zone")
    return dict(
        source=source, north_axis_deg=building["north_axis_deg"],
        spaces=[dict(guid=guids[uid], id=zone, source=source) for uid, zone in sorted(mapping.items())],
    )


def housing(config, site, operation, model):
    from bsa.roomair.optimization import planning
    from bsa.readback.codec import load_json

    if "outdoor_air" in config or site["brief"]["model"]["adapter"] != "swiss":
        raise ValueError("A roomair template without additional outdoor air and a Swiss survey are required")
    rooms, _ = planning.measure(load_json(model), config["brief"])
    zones = {r["id"]: r["key"] for r in rooms}
    if any(zones.get(uid) != zone for uid, zone in operation["zones"].items()):
        raise ValueError("Thermal identity and survey room disagree")


def command(config, rooms, trees, cases):
    zones = config["operation"]["zones"]
    demand = {}
    for tree, result in zip(trees, cases, strict=True):
        pressure = result["design"]["command_pa"]
        efficiency = config["fans"][result["fan"]]["efficiency"]
        for uid in tree["outlets"]:
            zone = zones[uid]
            if zone in demand:
                raise ValueError("Repeated thermal identity")
            demand[zone] = dict(flow_l_s=rooms[uid]["flow_l_s"], pressure_pa=pressure, total_efficiency=efficiency)
    if set(demand) != set(zones.values()):
        raise ValueError("Incomplete zone assignment")
    return dict(sorted(demand.items()))


def lighting_representatives(options):
    """Only identical room loads may reuse a thermal trial, regardless of total watts."""
    representatives, aliases = {}, {}
    for key, value in sorted(options.items()):
        loads = tuple(sorted(value.items())) if isinstance(value, dict) else value
        aliases[key] = representatives.setdefault(loads, key)
    return aliases


def fans_by_zone(duty):
    return {
        zone: dict(fan_pressure_rise_pa=row["pressure_pa"], fan_total_efficiency=row["total_efficiency"])
        for zone, row in duty.items()
    }


def check_fan_meter(fan_w, hours, kwh):
    if not isclose(fan_w * hours / 1000, kwh, abs_tol=1e-5, rel_tol=1e-7):
        raise ValueError("Annual fan meter differs from the routed flow and command")


def bind(template, operation, duty):
    config = deepcopy(template)
    if operation["method"] == "annual":
        v = config["project"]["building"]["operation"]["ventilation"]
        v.pop("fan_pressure_rise_pa")
        v.pop("fan_total_efficiency")
        v["fans_by_zone"] = fans_by_zone(duty)
        v["source"] += " " + operation["source"]
    else:
        config["outdoor_air"] = dict(source=operation["source"], background_ach=operation["background_ach"],
                                     zones=duty)
    return config


def build(config, mode, files):
    if mode == "annual":
        from bsa.annual_evaluator import build as factory
    else:
        from bsa.roomair.optimization import build as factory
    return factory(config, model=files["model"], epw=files["epw"], energyplus=files["energyplus"])
