"""Outdoor-hood geometry and station-wind sensitivity over a known operating mask.

Wind direction is a sensitivity input. The computed strip overlap is a
screen and does not resolve local pressure or plume transport.
"""

import math

import numpy as np

SHIFTS = (-10, -5, 0, 5, 10)
# The EMS mixing balance can leave picowatts when the coil is off. Apply
# this numerical zero only to the operating mask, never the energy ledger.
COOLING_ZERO_W = 1e-6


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
