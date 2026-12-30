"""Room overrides in degrees C. Preheat can raise the design duty only."""


def _value(room, brief, field):
    baseline = brief["loads"][field]
    overrides = brief.get("_room_" + field)
    return overrides.get(room["key"], baseline) if overrides else baseline


def heating(room, brief):
    return _value(room, brief, "heat_c")


def cooling(room, brief):
    return _value(room, brief, "cool_c")


def sizing_heat(room, b):
    occupied = heating(room, b)
    return max(occupied, b.get("_preheat", {}).get(room.get("key"), occupied))
