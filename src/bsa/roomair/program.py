"""Source-bound room use, gains and an independently supplied outdoor air duty.

outdoor_air adapts thermal_zone_get_outdoor_airflow_rate in the OpenStudio(R)
standards library, Copyright (c) 2008-2023 Alliance for Sustainable Energy, LLC.
See ventilation.LICENSE and ventilation-source.json. Other logic is BSA's.
"""

import math
import re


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
    from .design import cooling, sizing_heat

    p = requirements(room, b)
    loads = b["loads"]
    mass = p["outdoor_lps"] * 0.001 * loads["rho"]
    p["outdoor_sensible_w"] = mass * loads["cp"] * (
        loads["hot_c"] - cooling(room, b)
    ) + p.get("sizing_fan_w", p["fan_each_w"])
    p["outdoor_latent_w"] = mass * loads["latent_heat"] * loads["delta_w"]
    p["outdoor_heating_w"] = (
        mass * loads["cp"] * (sizing_heat(room, b) - loads["cold_c"])
    )
    return p


def validate_hours(config):
    for name in ("awake_hours", "operating_hours"):
        hours = config.get(name)
        if (
            not isinstance(hours, list)
            or not hours
            or any(type(h) is not int or h < 1 or h > 24 for h in hours)
            or len(set(hours)) != len(hours)
        ):
            raise ValueError("Distinct hour-ending times required for " + name)
    if not set(config["awake_hours"]) <= set(config["operating_hours"]):
        raise ValueError("No common air supply during occupancy")


def periods(config):
    """Compact local time intervals, including discontinuous and overnight runs."""
    validate_hours(config)

    def block(hours):
        intervals = []
        for end in sorted(hours):
            if intervals and intervals[-1][1] == end - 1:
                intervals[-1][1] = end
            else:
                intervals.append([end - 1, end])
        return ", ".join(f"{start:02d}-{end:02d}" for start, end in intervals)

    return {
        "air": block(config["operating_hours"]),
        "people": block(config["awake_hours"]),
    }


def schedule(put, config, *, operating=False):
    if operating:
        validate_hours(config)
    active = config["operating_hours" if operating else "awake_hours"]
    hours = []
    for i in range(1, 25):
        hours.extend([f"Until: {i:02d}:00", int(i in active)])
    put(
        "Schedule:Compact",
        "Running" if operating else "Occupied",
        "Fraction",
        "Through: 12/31",
        "For: AllDays",
        *hours,
    )


def objects(put, k, p):
    # Explicit heat inputs keep the specified sensible / latent split.
    for label, frac in [("sensible", 0), ("latent", 1)]:
        put(
            "OtherEquipment",
            k + label,
            "None",
            k,
            "Occupied",
            "EquipmentLevel",
            p[label + "_w"],
            "",
            "",
            frac,
            0,
            0,
        )
    if "fan_each_w" not in p:
        if (
            p.get("ventilation_system")
            != "Central outdoor air with balanced general extract"
        ):
            raise ValueError("Missing ventilation system")
        return
    put(
        "ZoneVentilation:DesignFlowRate",
        k + "Outdoor",
        k,
        "Running" if "duty_periods" in p else "Occupied",
        "Flow/Zone",
        p["outdoor_lps"] / 1000,
        "",
        "",
        "",
        "Balanced",
        p["fan_pa"],
        p["fan_efficiency"],
        1,
        0,
        0,
        0,
        -100,
        "",
        100,
        "",
        -100,
        "",
        -100,
        "",
        100,
        "",
        40,
        "Standard",
    )


FLOW = "Zone Ventilation Standard Density Volume Flow Rate"
POWER = "Zone Ventilation Fan Electricity Energy"
SENSIBLE = "Other Equipment Convective Heating Energy"
LATENT = "Other Equipment Latent Gain Energy"
TITLE = "Occupied loads and outdoor air"


def reconcile(room, b, awake, val, equal, *, operating=None):
    k = room["key"]
    gains = design_gains(room, b)
    flow = val(k, FLOW, "m3/s") * 1000
    fans = val(k, POWER) / 3600000
    if ("duty_periods" in gains) != (operating is not None):
        raise ValueError("Missing or unexpected ventilation hours " + k)
    on = awake if operating is None else operating
    equal(flow, on * gains["outdoor_lps"], k + " outdoor flow")
    equal(fans, on * 2 * gains["fan_each_w"] / 1000, k + " balanced ventilation fans")
    for source, code, watt in (
        ("SENSIBLE", SENSIBLE, "sensible_w"),
        ("LATENT", LATENT, "latent_w"),
    ):
        equal(
            val(k + source, code) / 3600, awake * gains[watt], k + " occupied " + source
        )
    return dict(
        **gains,
        occupied_hours=int(awake.sum()),
        min_on_lps=float(flow[on].min()),
        max_off_lps=float(flow[~on].max()) if (~on).any() else None,
        volume_m3=float(flow.sum() * 3.6),
        vent_fans_kwh=float(fans.sum()),
    ), fans


def comment(p):
    system = "Proposed pair" if p.get("dedicated_pair") else "Existing balanced"
    line = f"People {p['people']} / OA {p['outdoor_lps']:.2f} L/s / {system} / Verify"
    if "duty_periods" in p:
        duty = p["duty_periods"]
        line += f" / Air {duty['air']} / Occupied {duty['people']} local"
    return line


def verify_native(receipt, rows):
    expected = {
        row["key"]: [row["program"]["use"], comment(row["program"])]
        for row in rows
        if row.get("zone_key", row["key"]) == row["key"]
    }
    if receipt["survey"].get("program") != expected:
        raise ValueError("Reopened RVT room use, occupants or outdoor air")


def label(k, p, zone=None):
    if zone and zone != k:
        return f"{k} in {zone}"
    return f"{k}  {p['people']}p  {p['outdoor_lps']:.2f}"


def plan_header(annual):
    schedule = annual["base"].get("operation")
    if schedule is None:
        return "Design people and outdoor L/s    /    Existing balanced air    /    Verify on site"
    periods = schedule["periods"]
    duty = f"Air {periods['air']}    /    Occupied {periods['people']} local"
    if len(duty) > 66:
        duty = "Daily air and occupancy periods in performance report"
    if "balanced_ventilation" in annual.get("services", {}):
        return "People and outdoor L/s    /    Ventilation from M-301    /    " + duty
    return "People and outdoor L/s    /    Verify balanced air    /    " + duty


def verify_sheet(export, sheet, level, annual):
    import ezdxf

    x0, y0 = sheet["window"][:2]
    scale = sheet["scale"]
    texts = [
        ((e.dxf.insert.x - x0) / scale, (e.dxf.insert.y - y0) / scale, e.dxf.text)
        for e in ezdxf.readfile(export).modelspace().query("TEXT")
    ]
    if "operation" in annual["base"] and [
        s for x, y, s in texts if abs(x - 524) < 0.05 and abs(y - 395) < 0.05
    ] != [plan_header(annual)]:
        raise ValueError("Reopened ventilation hours on " + sheet["number"])
    for i, r in enumerate(level["rooms"]):
        k = r["key"]
        p = annual["base"]["zones"][r.get("zone_key", k)]["program"]
        if [
            s
            for x, y, s in texts
            if abs(x - (524 + 49 * i)) < 0.05 and abs(y - 380) < 0.05
        ] != [label(k, p, r.get("zone_key"))]:
            raise ValueError("Reopened headcount or ventilation " + k)


def fields(k, p):
    return [
        k,
        p["use"],
        str(p["people"]),
        f"{p['sensible_w']:.0f}",
        f"{p['latent_w']:.0f}",
        p["method"],
        f"{p['outdoor_lps']:.2f}",
        f"{p['min_on_lps']:.2f}",
        f"{p['vent_fans_kwh']:.2f}",
    ]


def pages(zones, b, page, row, txt, ink, rust):
    keys = sorted(zones)
    for first in range(0, len(keys), 6):
        page(
            TITLE,
            "Room gains are heat from people. Outdoor L/s refer to a separate balanced system at standard density. Fan energy includes supply and exhaust.",
        )
        cols = [40, 93, 214, 281, 365, 443, 520, 611, 706]
        row(
            122,
            cols,
            [
                "Room",
                "Use",
                "People",
                "Sens W",
                "Lat W",
                "Rule",
                "OA L/s",
                "Min L/s",
                "Fans kWh",
            ],
            True,
        )
        txt(37, 275, "Outdoor duty and sources", 13, ink, True)
        txt(
            37,
            296,
            "Components in L/s     /     People + floor area + fixed rate + air changes. The rule selects either their sum or the highest term.",
            10,
        )
        for i, k in enumerate(keys[first : first + 6]):
            p = zones[k]["program"]
            row(147 + i * 18, cols, fields(k, p))
            c = p["components_lps"]
            value = "   /   ".join(
                f"{c[t]:.2f}" for t in ("people", "area", "fixed", "volume")
            )
            txt(
                37,
                317 + i * 25,
                f"{k}    {value}     /     {p['count_basis']}    /    {p['fan_pa']:g} Pa per fan at {p['fan_efficiency']:.2%} total efficiency",
                9,
                ink,
            )
            txt(63, 328 + i * 25, p["source"], 8.5)
        prog = b["room_program"]
        txt(37, 478, prog["basis"].upper() + "    /    " + prog["source"], 10, ink)
        txt(
            37,
            501,
            "Min L/s covers every enabled hour including preconditioning. See the operating schedule for air and occupancy periods."
            if "operating_hours" in b["simulation"]
            else "Min L/s is the lowest simulated occupied flow. Scheduled people and ventilation are off outside the project occupied hours.",
            10,
        )
        txt(
            37,
            521,
            "Verify inlet and exhaust paths, controls, balance and measured delivery. No outdoor air is assigned to the recirculating heat pump.",
            10,
            rust,
            True,
        )


def verify_report(text, zones):
    body = " ".join(text.split())
    if TITLE not in body:
        raise ValueError("Missing occupied loads and outdoor air")
    for k, z in zones.items():
        if body.count(" ".join(fields(k, z["program"]))) != 1:
            raise ValueError("Outdoor air report row " + k)
