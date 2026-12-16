"""Station-weather sensitivity at the reopened outside-air connections.

Duct speed and the plan projection describe the issued geometry. Local
pressure coefficients, grille jets and exposure remain commissioning inputs.
"""

import math

import numpy as np

from bsa.split_system import wind
from . import bank_domains, bank_season

SHIFTS = (-10, -5, 0, 5, 10)
# The EMS mixing balance can leave picowatts when the coil is off. Apply
# this numerical zero only to the operating mask, never the energy ledger.
COOLING_ZERO_W = 1e-6


def cooling_hours(folder, sim, annual):
    """Read the actual coil load, including the first unoccupied operating hour."""
    masks = {}
    zones = annual["zones"]
    for key, (_, hours, value) in bank_season.profiles(folder, sim, zones):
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


def hoods(live, reserve_base):
    """Use controlled air duties with the measured sizes and network endpoints."""
    for bank in live["banks"]:
        for code, side in (("OA", "S"), ("EA", "E")):
            perf = bank["performance"]
            if "loaded" in perf:
                reserve = perf["loaded"]["reserve_pa"]
                loss = perf["loaded"]["sides"][side]
                margin = loss["margin_pa"]
            else:
                reserve = reserve_base
                margin = perf["limits_pa"][side] - perf["sides"][side]["required_pa"]
            yield code + bank["tag"], bank["network"], margin, reserve
    for circuit in live.get("separate_exhaust", {}).get("circuits", {}).values():
        duty = circuit["duty"]
        yield (
            circuit["entry"]["hood"],
            circuit["network"],
            duty["margin_pa"],
            duty["reserve_pa"],
        )


def hood(net, mark, margin, reserve, pressure):
    node = net["nodes"][mark]
    duct = net["ducts"]["D" + mark]
    speed = duct["q"] / 3600 / (math.pi * (duct["mm"] / 2000) ** 2)
    if (
        node["kind"] != "hood"
        or duct["role"] != "weather"
        or duct["system"] != mark[:2]
        or mark[:2] not in {"OA", "EA"}
        or duct["a" if mark.startswith("OA") else "b"] != mark
        or not (speed > 0 and math.isfinite(speed))
        or not math.isclose(speed, duct["velocity_ms"], abs_tol=1e-5)
        or not math.isfinite(margin)
        or margin < -1e-7
    ):
        raise ValueError("Check weather connection " + mark)
    return dict(
        role=duct["system"],
        xyz=node["xyz"],
        size=node["size"],
        duct_mm=duct["mm"],
        flow_lps=duct["q"] / 3.6,
        duct_ms=speed,
        spare_pa=margin,
        reserve_pa=reserve,
        over_spare_h=int(np.count_nonzero(pressure > margin + 1e-7))
        if pressure.size
        else None,
        over_limit_h=int(np.count_nonzero(pressure > margin + reserve + 1e-7))
        if pressure.size and reserve is not None
        else None,
    )


def alignment(source, receiver, valid, active, east, north):
    """Test a horizontal downwind strip through both plan bounding circles."""
    x, y, z = (b - a for a, b in zip(source["xyz"], receiver["xyz"], strict=True))
    width = sum(math.hypot(*e["size"][:2]) / 2 for e in (source, receiver))
    if not all(math.isfinite(v) for v in (x, y, z, width)) or width <= 0:
        raise ValueError("Invalid outdoor exposure geometry")
    moving = valid & active
    aligned = (
        moving
        & ((x * east + y * north) > 0)
        & (np.abs(x * north - y * east) <= width + 1e-9)
    )
    return dict(
        plan_m=math.hypot(x, y),
        rise_m=z,
        half_width_m=width,
        active_h=int(active.sum()),
        moving_h=int(moving.sum()),
        aligned_h=int(aligned.sum())
        if moving.any() and math.hypot(x, y) > width
        else None,
    )


def evaluate(live, sim, rho, station, cooling, *, reserve_base=0):
    direction, speed = station
    if direction.shape != (8760,) or speed.shape != (8760,) or not (0 < rho < math.inf):
        raise ValueError("Incomplete station or air density")
    on = np.isin(np.arange(8760) % 24 + 1, sim["operating_hours"])
    valid = on & np.isfinite(speed) & np.isfinite(direction)
    if np.any(speed[valid] < 0):
        raise ValueError("Negative station speed")
    moving = valid & (speed > 0)
    # Unit adverse differential Cp, one fan at a time. No site Cp is inferred.
    pressure = 0.5 * rho * speed[valid] ** 2
    openings = {}
    for mark, net, margin, reserve in hoods(live, reserve_base):
        if mark in openings:
            raise ValueError("Repeated outdoor mark " + mark)
        openings[mark] = hood(net, mark, margin, reserve, pressure)
    receivers = {k: v for k, v in openings.items() if v["role"] == "OA"}
    sources = {k: (v, on) for k, v in openings.items() if v["role"] == "EA"}
    outdoor = live.get("heat_rejection", {}).get("pairs", {})
    if outdoor.keys() != cooling.keys():
        raise ValueError("Outdoor unit duty coverage")
    for key, pair in outdoor.items():
        mask = cooling[key]
        if mask.shape != on.shape or mask.dtype != np.bool_ or np.any(mask & ~on):
            raise ValueError("Air or coil calendar " + key)
        if pair["outdoor"] != "O" + key or pair["outdoor"] in openings:
            raise ValueError("Outdoor unit mark " + key)
        sources[pair["outdoor"]] = (
            dict(xyz=pair["xyz"], size=pair["unit"]["size"]),
            mask,
        )
    # EPW directions are clockwise from north and identify the upwind side.
    radians = np.deg2rad(direction)
    east, north = -np.sin(radians), -np.cos(radians)
    pairs = {
        s: {
            k: alignment(src, rec, moving, active, east, north)
            for k, rec in receivers.items()
        }
        for s, (src, active) in sources.items()
    }
    return dict(
        basis="Hourly EPW speed at station height. Unit adverse differential pressure coefficient per fan independently.",
        site_verified=False,
        reentry_verified=False,
        weather_sha256=sim["epw_sha256"],
        cooling_zero_w=COOLING_ZERO_W,
        operating_h=int(on.sum()),
        missing_h=int((on & ~valid).sum()),
        calm_h=int((valid & ~moving).sum()),
        rho=rho,
        maximum_pa=float(pressure.max()) if pressure.size else None,
        openings=openings,
        pairs=pairs,
    )


def read(model, b, live, folder):
    if model.get("units") != wind.AXES:
        raise ValueError("Survey north required for outdoor exposure")
    sim = b["simulation"]
    epw = folder
    if bank_domains.enabled(sim):
        epw = folder / ("AH" + live["banks"][0]["tag"])
    series = wind.station(epw / "climate.epw", b)
    data = (
        cooling_hours(folder, sim, live["annual"]) if "heat_rejection" in live else {}
    )
    return series, data


def calculate(model, b, live, folder):
    series, data = read(model, b, live, folder)
    study = live.get("comparison", {}).get("intake_study", {})
    if study.get("status") == "selected":
        from . import bank_intake

        bank_intake.confirm(live, b["simulation"], series, data, study)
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
