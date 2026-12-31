"""Station-weather sensitivity at the reopened outside-air connections.

Duct speed and the plan projection describe the issued geometry. Local
pressure coefficients, grille jets and exposure remain commissioning inputs.
"""

import math

import numpy as np

from bsa.split_system import wind
from . import bank_history, intake_checks
from .wind_exposure import (
    SHIFTS as SHIFTS,
    COOLING_ZERO_W as COOLING_ZERO_W,
    hoods as hoods,
    hood as hood,
    alignment as alignment,
    evaluate as evaluate,
)

def cooling_hours(folder, sim, annual):
    """Read the actual coil load, including the first unoccupied operating hour."""
    masks = {}
    zones = annual["zones"]
    for key, (_, hours, value) in bank_history.profiles(folder, sim, zones):
        tag = zones[key]["unit"]
        if tag in masks:
            continue
        load = value("EMS", tag + " Cooling", "W")
        if (
            load.shape != (8760,)
            or not np.array_equal(hours, np.arange(8760) % 24 + 1)
            or not np.isfinite(load).all()
            or np.any(load < 0)
            or not math.isclose(
                float(load.sum()) / 1000,
                annual["systems"][tag]["cooling_kwh_th"],
                abs_tol=1e-5,
            )
        ):
            raise ValueError("Weather and cooling history disagree at " + tag)
        masks[tag] = load > COOLING_ZERO_W
    return masks


def read(model, b, live, folder):
    if model.get("units") != wind.AXES:
        raise ValueError("Survey north required for outdoor exposure")
    sim = b["simulation"]
    epw = folder
    if bank_history.enabled(sim):
        epw = bank_history.handler_folder(folder, "AH" + live["banks"][0]["tag"])
    series = wind.station(epw / "climate.epw", b)
    data = (
        cooling_hours(folder, sim, live["annual"]) if "heat_rejection" in live else {}
    )
    return series, data


def calculate(model, b, live, folder):
    series, data = read(model, b, live, folder)
    study = live.get("comparison", {}).get("intake_study", {})
    if study.get("status") == "selected":
        intake_checks.confirm(live, b["simulation"], series, data, study)
    return evaluate(
        live,
        b["simulation"],
        b["loads"]["rho"],
        series,
        data,
        reserve_base=b["shared_air"].get("fan_reserve_pa", 0),
    )


def summary(data):
    return dict(
        openings=len(data["openings"]),
        pairs=sum(map(len, data["pairs"].values())),
        missing_h=data["missing_h"],
        site_verified=False,
        reentry_verified=False,
    )


def report(data, study, page, text, row, checks):
    """Report the whole weather screen. The full pair matrix stays in the issue."""
    import textwrap

    def show(x, fmt="%d"):
        return "-" if x is None else fmt % x

    def table(title, subtitle, columns, head, records, notes):
        checks.append(title)
        for offset in range(0, len(records), 12):
            page(title, subtitle)
            row(117, columns, head, True)
            for i, values in enumerate(records[offset : offset + 12]):
                row(139 + i * 18, columns, values)
            for i, line in enumerate(notes):
                text(36, 368 + i * 21, line, 9.5)

    records = []
    for mark, e in sorted(data["openings"].items()):
        records.append(
            [
                mark,
                "%.1f" % e["flow_lps"],
                "%.1f" % e["duct_mm"],
                "%.3f" % e["duct_ms"],
                "%.3f" % e["spare_pa"],
                show(e["reserve_pa"], "%.1f"),
                show(e["over_spare_h"]),
                show(e["over_limit_h"]),
            ]
        )
    table(
        "Station weather and fan margin",
        "Sensitivity at the reopened outside air connections    /    One fan at a time    /    No field measurements",
        [40, 140, 220, 305, 404, 509, 627, 722],
        [
            "MARK",
            "L/s",
            "D mm",
            "DUCT m/s",
            "SPARE Pa",
            "RESERVE Pa",
            "INTO h",
            "OVER h",
        ],
        records,
        [
            "Scheduled hours    %d    /    Missing wind    %d    /    Calm    %d    /    Highest test pressure    %s Pa"
            % (
                data["operating_h"],
                data["missing_h"],
                data["calm_h"],
                show(data["maximum_pa"], "%.2f"),
            ),
            "Test pressure = 0.5 x %.3f kg/m3 x station speed squared. Assume an adverse differential pressure coefficient of one."
            % data["rho"],
            "SPARE is after project reserve and any specified filter test. INTO counts hours above spare. OVER counts the subset above both margins.",
            "These are separate sensitivities. Operating hours follow the simulation. A dash means insufficient data.",
            "Station speed has no correction to the local hood height. Pressure coefficients, shelter and the building pressure remain unknown.",
            "Duct speeds use air duty and the reopened bore. Confirm grille free area, outlet jet, installed resistance and fan response.",
            "The annual energy calculation retains the specified air duty and clean filters. The test cannot predict actual delivered air.",
        ],
    )
    records = []
    for source, options in sorted(data["pairs"].items()):
        name = min(
            options,
            key=lambda k: (-(options[k]["aligned_h"] or 0), options[k]["plan_m"], k),
        )
        p = options[name]
        records.append(
            [
                source,
                name,
                "%.2f" % p["plan_m"],
                "%+.2f" % p["rise_m"],
                "%.3f" % p["half_width_m"],
                str(p["active_h"]),
                str(p["moving_h"]),
                show(p["aligned_h"]),
            ]
        )
    notes = [
        "EA follows fan hours. OAH uses simulated coil cooling above %.6f W to exclude floating-point noise. Energy totals use all loads."
        % data["cooling_zero_w"],
        "The wind points from the source towards the intake when their plan projections overlap across the wind. BAND sums the two plan radii.",
        "The table shows the most aligned intake per source. RISE is intake minus source elevation. See performance.json for every pair.",
        "Calm and missing winds are excluded. A dash indicates no moving sample or overlapping footprints.",
        "This screen ignores intervening walls, elevation, local wind, discharge momentum and heat rise. Verify re-entry and recirculation on site.",
    ]
    if study:
        notes.append(
            "Make-up relocation    /    "
            + study["status"]
            + "    /    Wall alternatives examined    "
            + str(study.get("examined", 0))
        )
        if study["status"] == "selected":
            notes.extend(
                [
                    "%s    /    Shift %.0f mm    /    %d fewer aligned source-hours    /    Largest window change %+.5f dB"
                    % (
                        study["hood"],
                        1000 * study["travel_m"],
                        study["fewer_pair_hours"],
                        study["max_receiver_delta_db"],
                    ),
                    "Checked each source at -10, -5, 0, +5 and +10 degrees. The hours can overlap. No change to the sound budget or fan duty.",
                ]
            )
        else:
            notes.append(textwrap.shorten(study["reason"], width=110))
    table(
        "Intakes downwind of exhaust and outdoor plant",
        "Hourly station bearings in the survey north frame    /    Direction screen only    /    Site verification required",
        [40, 146, 240, 330, 414, 507, 610, 717],
        [
            "SOURCE",
            "INTAKE",
            "PLAN m",
            "RISE m",
            "BAND m",
            "ACTIVE h",
            "MOVING h",
            "ALIGNED h",
        ],
        records,
        notes,
    )
