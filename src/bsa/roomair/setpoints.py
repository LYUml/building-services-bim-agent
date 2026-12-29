"""Room thermostat values shared by sizing, EnergyPlus templates and hourly checks."""


def _value(room, brief, field):
    baseline = brief["loads"][field]
    overrides = brief.get("_room_" + field)
    return overrides.get(room["key"], baseline) if overrides else baseline


def heating(room, brief):
    return _value(room, brief, "heat_c")


def cooling(room, brief):
    return _value(room, brief, "cool_c")


def thermostats(put, brief, rooms, *, shared=False):
    """Emit one combined override per room. Keep the historical common control."""
    heating_by_zone = brief.get("_room_heat_c", {})
    cooling_by_zone = brief.get("_room_cool_c", {})
    overrides = heating_by_zone.keys() | cooling_by_zone.keys()
    if shared:
        if overrides or "room_program" not in brief:
            raise ValueError("Shared air requires room gains and common setpoints")
        return overrides

    from . import preheat

    by_key = {r["key"]: r for r in rooms}
    if overrides - by_key.keys() or cooling_by_zone.keys() & brief.get("_preheat", {}).keys():
        raise ValueError("Unknown or conflicting room temperature controls")
    preheat.thermostats(put, brief)
    params = brief["loads"]
    put("HVACTemplate:Thermostat", "Control", "", params["heat_c"], "", params["cool_c"])
    for key in sorted(overrides):
        room = by_key[key]
        heat_c, cool_c = heating(room, brief), cooling(room, brief)
        if not heat_c < cool_c:
            raise ValueError("Heating and cooling must leave a deadband for " + key)
        put("HVACTemplate:Thermostat", key + "Control", "", heat_c, "", cool_c)
    return overrides
