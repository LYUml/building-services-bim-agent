"""Check requested water settings and allocate a room emitter before simulation.

The design flow uses the declared model's fixed water properties. The rating
and metered heat checks use the temperature-dependent table separately.
"""

import math

WATER_CP = 4180
WATER_DENSITY = 990


def validate(b):
    spec = b["control_study"]["radiant"]
    s = b["simulation"]
    fields = {
        "supply_c",
        "drop_k",
        "source_w",
        "loop_l",
        "pump_pa",
        "pump_efficiency",
        "motor_efficiency",
        "floor_share",
    }

    def positive(v):
        return type(v) in (int, float) and math.isfinite(v) and v > 0

    if (
        not isinstance(spec, dict)
        or set(spec) - {"fallback_supply_c"} != fields | {"source", "basis", "options"}
        or spec["basis"] != "assumption"
        or not isinstance(spec["source"], str)
        or not spec["source"].isascii()
        or not spec["source"].isprintable()
        or not spec["source"].strip()
        or len(spec["source"]) > 110
        or "electricity_basis" not in s
        or "operating_hours" not in s
    ):
        raise ValueError(
            "Radiant study needs a sourced assumption, scheduled hours and fixed COP"
        )
    if (
        not all(positive(spec[k]) for k in fields)
        or not 0 < spec["pump_efficiency"] <= spec["motor_efficiency"] <= 1
        or not spec["floor_share"] < 1
        or not b["loads"]["heat_c"]
        < spec["supply_c"] - spec["drop_k"]
        < spec["supply_c"]
        <= 80
    ):
        raise ValueError(
            "Check water temperatures, radiation shares and pump assumptions"
        )
    fallback = spec.get("fallback_supply_c", [])
    if (
        not isinstance(fallback, list)
        or len(fallback) > 4
        or any(not positive(t) or not spec["supply_c"] < t <= 80 for t in fallback)
        or fallback != sorted(set(fallback))
    ):
        raise ValueError(
            "Give up to four distinct higher fallback supply temperatures in order"
        )
    options = spec["options"]
    if (
        not isinstance(options, list)
        or not 1 <= len(options) <= 4
        or any(
            not isinstance(o, dict)
            or set(o) != {"rated_w", "radiant_fraction"}
            or not all(positive(v) for v in o.values())
            or o["rated_w"] > spec["source_w"]
            or o["radiant_fraction"] >= 1
            for o in options
        )
        or len({(o["rated_w"], o["radiant_fraction"]) for o in options}) != len(options)
    ):
        raise ValueError("Specify distinct radiant options within source capacity")


def shares(room, floor):
    """Weight opaque wall receivers by modelled net area, leaving the glazing out."""
    k = room["key"]
    walls = {}
    for i, e in enumerate(room["edges"]):
        area = math.dist(e["a"], e["b"]) * room["h"] - e["glass"]
        if not math.isfinite(area) or area < -1e-6:
            raise ValueError("Invalid radiant receiver area in " + k)
        if area > 1e-6:
            walls[k + "W" + str(i)] = area
    if not 1 <= len(walls) <= 99:
        raise ValueError("Check number of radiant receivers for " + k)
    total = sum(walls.values())
    return {
        k + "F": floor,
        **{name: (1 - floor) * area / total for name, area in walls.items()},
    }


def proposal(room, spec, option):
    mass = option["rated_w"] / (WATER_CP * spec["drop_k"])
    flow = mass / WATER_DENSITY
    return dict(
        key=room["key"],
        **option,
        **{k: v for k, v in spec.items() if k != "options"},
        receivers=shares(room, spec["floor_share"]),
        design_kg_s=mass,
        design_m3_s=flow,
        pump_w=flow * spec["pump_pa"] / spec["pump_efficiency"],
    )
