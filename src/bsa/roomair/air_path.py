"""Terminal duty, pressure, throw and unobstructed room coverage."""

import math

import numpy as np
import shapely as sh
from fluids.numerics import interp

from bsa.air_coverage import SightGrid
from bsa.field import spaces
from bsa.split_system.rating_curve import LPS_PER_CFM


def diffuser(q_lps, mm, table):
    cfm = q_lps / LPS_PER_CFM
    curve = table[str(mm)]
    flow, reach, dp = zip(*curve, strict=True)
    if not 0 < flow[0] <= cfm <= flow[-1] or any(y <= x for x, y in zip(flow, flow[1:])):
        raise ValueError("Throw outside catalogue")
    return interp(cfm, flow, reach) * 0.3048, interp(cfm, flow, dp) * 249.08891


def hydraulic(device, span, b, *, terminal="TMRA"):
    return hydraulic_path(device, span - 0.52 - 0.9, b, terminal=terminal)


def hydraulic_path(device, length, b, *, terminal="TMRA"):
    """Use the complete clear duct length of both legs of a room circuit."""
    limits = b["limits"]
    q = device[5]
    d = device[8] * 0.001
    table = b["tmra"]
    if b.get("split"):
        # One product row for duty point, pressure and throw at both filter states.
        from bsa.split_system.terminal_catalogue import rows

        table = {str(device[8]): [[v[0], v[3], v[4]] for v in rows(terminal, device[8])]}
    elif terminal != "TMRA":
        raise ValueError("Alternative terminal requires a split-system brief")
    t50, terminal_pa = diffuser(q, device[8], table)
    v = q * 0.001 / (math.pi * d * d / 4)
    pressure = (
        (limits["friction_factor"] * length / d + limits["k"]) * 0.5 * b["loads"]["rho"] * v**2
        + terminal_pa
        + limits["return_pa"]
    )
    if min(t50, pressure) > 0 and pressure <= device[6] and v <= limits["maximum_speed"] and length >= 0.29:
        return dict(
            t50_m=t50,
            terminal_pa=terminal_pa,
            external_pa=pressure,
            spare_pa=device[6] - pressure,
            velocity_ms=v,
            duct_m=length,
        )
    raise ValueError("Duct, fan or clearance out of range")


def performance(r, b, device, coords, *, terminal="TMRA", sight=None, enclosure=None):
    if b.get("split"):
        from bsa.split_system.terminal_catalogue import check

        check(b, terminal, device, r)
    p = spaces.polygon(r)
    walls = enclosure if enclosure is not None else p
    sx, sy, rx, ry = coords
    line = sh.LineString([(sx, sy), (rx, ry)])
    clearance = max(0.51, b["limits"]["terminal_wall_m"], device[7] / 2000 + 0.075)
    if not 1.72 - 1e-5 <= line.length <= 2.32 + 1e-5 or not walls.covers(line.buffer(clearance)):
        raise ValueError("Room service envelope " + r["id"])
    if enclosure is not None and not p.covers(sh.Point(sx, sy)):
        raise ValueError("Supply outside service sector")
    if r["h"] - 0.44 < b["limits"]["free_m"] - 1e-6:
        raise ValueError("Clear height")
    h = hydraulic(device, line.length, b, terminal=terminal)
    t50 = h["t50_m"]
    c = sh.Point(sx, sy)
    far = max(math.dist((sx, sy), pt) for pt in sh.get_coordinates(p))
    near = c.distance(walls.boundary)
    # Intersect in plan and exclude points behind recesses. This is not ADPI.
    if sight is None:
        sight = SightGrid(p)
    elif sight.room != p:
        raise ValueError("Sight grid belongs to a different room")
    pts = sight.points
    visible = sight.visible(sx, sy)
    distance = np.hypot(pts[:, 0] - sx, pts[:, 1] - sy)
    cover = float(np.mean(visible & (distance <= t50)))
    ratio = t50 / far
    limits = b["limits"]
    passed = (
        limits["min_t50_ratio"] <= ratio <= limits["max_t50_ratio"] and cover >= limits["minimum_coverage"]
    )
    taps = []
    for q in b.get("cooling_speeds_lps", {}).get(device[0], []):
        candidate = list(device)
        candidate[5] = q
        try:
            reading = hydraulic(candidate, line.length, b, terminal=terminal)
        except (ValueError, KeyError):
            taps.append(dict(q_lps=q, status="review"))
            continue
        radius = reading["t50_m"]
        fraction = float(np.mean(visible & (distance <= radius)))
        ok = (
            limits["min_t50_ratio"] <= radius / far <= limits["max_t50_ratio"]
            and fraction >= limits["minimum_coverage"]
        )
        taps.append(dict(q_lps=q, coverage=fraction, status="pass" if ok else "fail", **reading))
    return dict(
        **h,
        **(dict(terminal=terminal) if terminal != "TMRA" else {}),
        speed_checks=taps,
        max_distance_m=far,
        nearest_wall_m=near,
        throw_ratio=ratio,
        coverage=cover,
        shadow_fraction=1 - float(np.mean(visible)),
        geometry_screen=passed,
    )
