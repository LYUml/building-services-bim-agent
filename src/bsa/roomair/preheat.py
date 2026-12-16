"""Bounded pre-occupancy heating with fixed occupied thermostat settings."""

import math

import numpy as np

from . import startup


def validate(b):
    cfg = b["control_study"].get("preheat")
    s = b["simulation"]
    if not isinstance(cfg, dict) or set(cfg) - {"refine_step_c"} != {
        "hours_ending",
        "heating_c",
        "max_extra_peak_kw",
    }:
        raise ValueError("Specify preheat hours, temperatures and peak allowance")
    if "operating_hours" not in s or "electricity_basis" not in s:
        raise ValueError(
            "Preheat requires scheduled operation and the project electricity basis"
        )
    hours = cfg["hours_ending"]
    if (
        not isinstance(hours, list)
        or not hours
        or any(type(t) is not int for t in hours)
        or not set(hours) <= set(s["operating_hours"])
        or hours != list(range(hours[0], min(s["awake_hours"])))
    ):
        raise ValueError(
            "Preheat hours must end at first occupancy within the operating period"
        )
    values = cfg["heating_c"]
    extra = cfg["max_extra_peak_kw"]
    if (
        not isinstance(values, list)
        or not 1 <= len(values) <= 6
        or any(
            type(t) not in (int, float) or not math.isfinite(t)
            for t in [*values, extra]
        )
        or len(set(values)) != len(values)
        or extra < 0
        or any(
            not b["loads"]["heat_c"] < t < b["loads"]["cool_c"] or round(t, 2) != t
            for t in values
        )
    ):
        raise ValueError("Check preheat choices, cooling limit and peak allowance")
    if "refine_step_c" in cfg:
        startup.choices(b)


def period(b):
    hours = b["control_study"]["preheat"]["hours_ending"]
    return f"{hours[0] - 1:02d}-{hours[-1]:02d}"


def temperatures(b, k, hour, usual):
    if k not in b.get("_preheat", {}):
        return usual
    settings = b["control_study"]["preheat"]
    selected = b["_preheat"][k]
    if selected not in startup.choices(b):
        raise ValueError("Unauthorised preheat setpoint")
    return np.where(np.isin(hour, settings["hours_ending"]), selected, usual)


def thermostats(put, b):
    if not b.get("_preheat"):
        return
    validate(b)
    put("ScheduleTypeLimits", "PreheatC", "", "", "Continuous", "Temperature")
    for k in sorted(b["_preheat"]):
        if k in b.get("_room_heat_c", {}):
            raise ValueError("Preheat keeps occupied conditions fixed")
        hours = np.arange(1, 25)
        slots = []
        for end, setting in zip(
            hours, temperatures(b, k, hours, b["loads"]["heat_c"]), strict=True
        ):
            slots.extend([f"Until: {end:02d}:00", setting])
        put(
            "Schedule:Compact",
            k + "Start",
            "PreheatC",
            "Through: 12/31",
            "For: AllDays",
            *slots,
        )
        put(
            "HVACTemplate:Thermostat",
            k + "Control",
            k + "Start",
            "",
            "",
            b["loads"]["cool_c"],
        )


def candidates(report, targets):
    """Avoid heating a room with only warm failures or invalid samples."""
    rooms = []
    for k in targets:
        cold = False
        for mode in ("base", "near_rating"):
            z = report[mode]["zones"][k]
            by = report[mode]["comfort_hours"][k]
            if any(row["unknown_h"] for row in by.values()):
                break
            if not z["unmet_pass"] and z["unmet_heating_h"] > z["unmet_cooling_h"]:
                cold = True
            if any(
                row["shortfall_h"] and row["cold_h"] >= row["shortfall_h"]
                for row in by.values()
            ):
                cold = True
        else:
            if cold:
                rooms.append(k)
    return rooms


def choice(study):
    return study["attempts"][study["selected"]].get("preheat", {})


def note(room, b):
    k = room["key"]
    if k in b.get("_preheat", {}):
        return f" / Preheat {period(b)} local at {b['_preheat'][k]:g} C"
    return ""


TITLE = "Pre-occupancy heating review"


def rows(study):
    initial = study["attempts"][0]["cases"]
    for i, test in enumerate(study["attempts"]):
        if not test.get("preheat") or "cases" not in test or "fan_pa" in test:
            continue
        for k, value in sorted(test["preheat"].items()):
            for mode, label in (("base", "P"), ("near_rating", "R")):
                old, new = initial[mode], test["cases"][mode]
                before, after = [
                    min(q["rooms"][k][s] for s in ("comfort", "sensitivity"))
                    for q in (old, new)
                ]
                yield [
                    k,
                    label,
                    f"{value:g}",
                    str(before),
                    str(after),
                    f"{new['total_kwh'] - old['total_kwh']:+.2f}",
                    f"{new['hvac_peak_kw'] - old['hvac_peak_kw']:+.3f}",
                    "Selected"
                    if i
                    == study.get("ventilation_pressure", {}).get(
                        "baseline", study["selected"]
                    )
                    else "Rejected"
                    if test["reasons"]
                    else "Feasible",
                ]


def authority(study):
    return f"Preheat {study['preheat_period']} local    /    Peak increase limit {study['preheat']['max_extra_peak_kw']:g} kW    /    Occupied settings held fixed"


def pages(study, page, row, txt, ink, rust):
    if "preheat" not in study:
        return
    data = list(rows(study))
    for first in range(0, max(1, len(data)), 12):
        page(
            TITLE,
            "P is the primary model. R is the near-rating sensitivity. Hours show the lower passing count across the two occupied air speeds.",
        )
        txt(37, 120, authority(study), 12, ink, True)
        cols = [41, 121, 189, 292, 389, 485, 591, 695]
        row(
            157,
            cols,
            [
                "Room",
                "Case",
                "Start C",
                "Before h",
                "After h",
                "Site kWh",
                "Peak kW",
                "Decision",
            ],
            True,
        )
        for i, entry in enumerate(data[first : first + 12]):
            row(180 + i * 20, cols, entry)
        if not data:
            txt(
                38,
                211,
                "No eligible preheat simulation. Check cold hours, missing data and equipment capacity.",
                11,
                rust,
            )
        txt(
            37,
            450,
            "Electricity change covers the full issue. Peak is the change in coincident hourly HVAC demand. These values repeat across the targeted rooms.",
            10,
        )
        txt(
            37,
            474,
            "Both models must meet occupied comfort and unmet time limits in every room. Additional demand and energy must remain within the brief.",
            10,
        )
        txt(
            37,
            498,
            "Confirm time controls, minimum thermostat increments, deadband, recovery time and product data before implementing the schedule.",
            10,
            rust,
            True,
        )
        txt(37, 522, study["source"], 10, ink)
    startup.pages(study, page, row, txt, ink, rust)


def verify_report(text, study):
    if "preheat" not in study:
        return
    body = " ".join(text.split())
    startup.verify(body, study)
    data = list(rows(study))
    if (
        body.count(TITLE) != max(1, (len(data) + 11) // 12)
        or " ".join(authority(study).split()) not in body
    ):
        raise ValueError("Preheat authority differs from report")
    if any(body.count(" ".join(row)) != 1 for row in data):
        raise ValueError("Preheat comparison differs from report")
