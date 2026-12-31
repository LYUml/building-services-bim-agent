"""Source-bound room use, gains and an independently supplied outdoor air duty.

outdoor_air adapts thermal_zone_get_outdoor_airflow_rate in the OpenStudio(R)
standards library, Copyright (c) 2008-2023 Alliance for Sustainable Energy, LLC.
See ventilation.LICENSE and ventilation-source.json. Other logic is BSA's.
"""

import math
import re

from bsa.unit_selection.temperatures import cooling, sizing_heat
from .occupancy_schedule import periods
from .outdoor_loads import additions


def flatten(levels):
    return [r for level in levels for r in level["rooms"]]


def outdoor_air(area, volume, people, policy):
    """One zone per space. Return L/s by component as well as the specified method."""
    flows = dict(
        people=people * policy["lps_person"],
        area=area * policy["lps_m2"],
        fixed=policy["fixed_lps"],
        volume=volume * policy["ach"] * 1000 / 3600,
    )
    if policy["method"] == "Maximum":
        rate = max(flows.values())
    elif policy["method"] == "Sum":
        rate = sum(flows.values())
    else:
        raise ValueError("Unknown outdoor air method")
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError("Positive occupied outdoor duty required")
    return rate, flows


def number(v, name, positive=False):
    if (
        type(v) not in (int, float)
        or not math.isfinite(v)
        or v < 0
        or positive
        and not v
    ):
        raise ValueError("Check room use parameter " + name)
    return v


def reference(s):
    if not isinstance(s, str) or not s.strip() or len(s) > 112 or not s.isprintable():
        raise ValueError("Specify a printable room programme source")
    return s


def validate(program, rooms):
    if not isinstance(program, dict) or set(program) != {
        "basis",
        "source",
        "uses",
        "rooms",
    }:
        raise ValueError("Specify room programme source, uses and room overrides")
    reference(program["source"])
    if program["basis"] not in ("brief", "assumption", "survey"):
        raise ValueError("Distinguish room use evidence and assumptions")
    ids = {r["id"] for r in rooms}
    if not isinstance(program["rooms"], dict) or set(program["rooms"]) - ids:
        raise ValueError("Unknown room programme override")
    for override in program["rooms"].values():
        if not isinstance(override, dict) or set(override) - {
            "use",
            "people",
            "source",
        }:
            raise ValueError("Unknown room change")
        reference(override.get("source"))
        if "people" in override and (
            type(override["people"]) is not int or override["people"] < 1
        ):
            raise ValueError("Positive integer design headcount required")
    uses = program["uses"]
    required = {"m2_person", "sensible_w_person", "latent_w_person", "outdoor"}
    air = {
        "method",
        "lps_person",
        "lps_m2",
        "fixed_lps",
        "ach",
        "fan_pa",
        "fan_efficiency",
    }
    if not isinstance(uses, dict) or not uses:
        raise ValueError("Provide room use profiles")
    for name, p in uses.items():
        if (
            not re.fullmatch(r"[A-Z][A-Z0-9_]{0,14}", name)
            or not isinstance(p, dict)
            or set(p) != required
        ):
            raise ValueError("Check use profile " + name)
        for key in required - {"outdoor"}:
            number(p[key], key, True)
        oa = p["outdoor"]
        if (
            not isinstance(oa, dict)
            or set(oa) != air
            or oa["method"] not in ("Sum", "Maximum")
        ):
            raise ValueError("Specify the outdoor flow method and four components")
        for key in air - {"method"}:
            number(oa[key], key, key in ("fan_pa", "fan_efficiency"))
        if oa["fan_efficiency"] > 1:
            raise ValueError("Use a fractional fan efficiency")
    for r in rooms:
        name = program["rooms"].get(r["id"], {}).get("use", r["kind"])
        if not isinstance(name, str) or name not in uses:
            raise ValueError("Missing use profile for " + r["id"])


def requirements(room, b, *, central=False):
    prog = b["room_program"]
    override = prog["rooms"].get(room["id"], {})
    name = override.get("use", room["kind"])
    p = prog["uses"][name]
    oa = p["outdoor"]
    area = room["net_area_m2"]
    count = override.get("people", math.ceil(area / p["m2_person"]))
    rate, flows = outdoor_air(area, area * room["h"], count, oa)
    if central:
        fans = dict(
            ventilation_system="Central outdoor air with balanced general extract"
        )
    else:
        target = b.get("_ventilation_pa", {}).get(room.get("key"), oa["fan_pa"])
        fans = dict(
            fan_each_w=rate * 0.001 * target / oa["fan_efficiency"],
            fan_pa=target,
            **(
                dict(sizing_fan_w=rate * 0.001 * oa["fan_pa"] / oa["fan_efficiency"])
                if target != oa["fan_pa"]
                else {}
            ),
            fan_efficiency=oa["fan_efficiency"],
            ventilation_system="External balanced supply and exhaust during occupied hours",
        )
        if "operating_hours" in b.get("simulation", {}):
            fans.update(
                ventilation_system="External balanced supply and exhaust during system hours",
                duty_periods=periods(b["simulation"]),
            )
            if "balanced_ventilation" in (b.get("split") or {}):
                fans.update(
                    ventilation_system="Proposed dedicated balanced supply and exhaust during system hours",
                    dedicated_pair=True,
                )
    return dict(
        use=name,
        people=count,
        source=override.get("source", prog["source"]),
        basis=prog["basis"],
        count_basis="specified" if "people" in override else "area",
        sensible_w=count * p["sensible_w_person"],
        latent_w=count * p["latent_w_person"],
        method=oa["method"],
        components_lps=flows,
        outdoor_lps=rate,
        **fans,
        field_verified=False,
    )


def design_gains(room, b):
    p = requirements(room, b)
    loads = b["loads"]

    p.update(additions(loads, p["outdoor_lps"], p.get("sizing_fan_w", p["fan_each_w"]),
                       cooling(room, b), sizing_heat(room, b)))
    return p
