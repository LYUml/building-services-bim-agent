"""Separate design-day reference. Solve three simultaneous nodal balances with NumPy.

No solver, BSA modules, room annotations, calculated airflows or gains from a submission.
"""

import math
from itertools import pairwise
import numpy as np
import shapely as sh
from shapely.geometry import Point


def facades(items):
    inside = {
        e["id"]: e["p"]
        for e in items
        if e["category"] == "area"
        and e["kind"]
        not in {"TERRACE", "BALCONY", "WINTERGARTEN", "OUTDOOR_VOID", "VOID", "LOGGIA"}
    }
    mask = sh.union_all(list(inside.values()))
    sh.prepare(mask)
    glass = {k: [] for k in inside}
    for w in items:
        if w["kind"] != "WINDOW" or not inside:
            continue
        center = w["p"].centroid
        k = min(inside, key=lambda k: (center.distance(inside[k]), k))
        if center.distance(inside[k]) > 0.55:
            continue
        line = sh.shortest_line(inside[k], center)
        x, y = line.coords[0]
        u, v = max(
            pairwise(w["p"].minimum_rotated_rectangle.exterior.coords),
            key=lambda item: math.dist(*item),
        )
        d = math.dist(u, v)
        dx, dy = (v[1] - u[1]) / d, (u[0] - v[0]) / d
        normal = 1 if dx * (center.x - x) + dy * (center.y - y) > 0 else -1
        glass[k].append((d * w["h"], normal * dx, normal * dy))
    return mask, glass


def outside_length(p, mask):
    length = 0
    for part in sh.get_parts(p):
        a = part.exterior
        sign = 1 if a.is_ccw else -1
        for (x, y), (X, Y) in pairwise(a.coords):
            size = math.hypot(X - x, Y - y)
            if size == 0:
                continue
            # Finer than the 200 mm maximum specified for the exercise.
            n = math.ceil(size / 0.1)
            t = (np.arange(n) + 0.5) / n
            inside = sh.contains_xy(
                mask,
                x + (X - x) * t + sign * 0.5 * (Y - y) / size,
                y + (Y - y) * t + sign * 0.5 * (x - X) / size,
            )
            length += size * (1 - np.mean(inside))
    return length


def humidity(t, rh, p):
    # Independent Magnus check of design-day humidity near the summer setpoint.
    pv = rh * 610.94 * math.exp(17.625 * t / (t + 243.04))
    return 0.621945 * pv / (p - pv)


def calculate(r, flow, context, b, low, high):
    mask, glass = context
    l, a = b["loads"], b["air"]
    windows = glass[r["id"]]
    size = r["p"].area
    gl = sum(w[0] for w in windows)
    total = 2 * size + r["p"].length * r["h"]
    mass = 2.5 * size
    h_w = gl * l["u_window"]
    h_ms = 9.1 * mass
    h_is = 3.45 * total
    h_o = max(0, outside_length(r["p"], mask) * r["h"] - gl) * l["u_wall"]
    h_o += size * (
        l["u_base"] * (abs(r["z"] - low) < 0.05)
        + l["u_roof"] * (abs(r["z"] - high) < 0.05)
    )
    leak = size * r["h"] * l["infiltration_ach"]
    h_v = (leak + flow * (1 - a["hr_sensible_fraction"])) * a["rho"] * a["cp"] / 3600
    c = 2 * size * l["mass_j_m2k"] / 3600
    matrix = np.array(
        [
            [c + h_ms + h_o, -h_ms, 0],
            [-h_ms, h_ms + h_is + h_w, -h_is],
            [0, -h_is, h_is + h_v],
        ]
    )
    inv = np.linalg.inv(matrix)
    days = []
    for season in ("summer", "winter"):
        forcing = []
        summer = season == "summer"
        for i, t in enumerate(l[season + "_c"]):
            people = size * l["gains_fraction"][i]
            half = 0.5 * people * l["internal_sensible_w_m2"]
            theta = math.radians(15 * (i - 6))
            radiation = 0
            if summer and 6 < i < 18:
                for area, e, n in windows:
                    radiation += (
                        area
                        * l["shgc"]
                        * math.sin(theta)
                        * (
                            l["summer_diffuse_peak_w_m2"]
                            + l["summer_facade_peak_w_m2"]
                            * max(0, e * math.cos(theta) - n * math.sin(theta))
                        )
                    )
            humidity_w = 0
            if summer:
                d = humidity(t, l["summer_rh"], l["pressure_pa"]) - humidity(
                    l["indoor_cool_c"], l["indoor_rh"], l["pressure_pa"]
                )
                humidity_w = (
                    people * l["internal_latent_w_m2"]
                    + max(0, d)
                    * (2501000 + 1860 * l["indoor_cool_c"])
                    * a["rho"]
                    * (flow + leak)
                    / 3600
                )
            solar = half + radiation
            rhs = [
                h_o * t + solar * mass / total,
                h_w * t + solar * (1 - mass / total - h_w / (9.1 * total)),
                h_v * t + half,
            ]
            forcing.append((inv @ rhs, humidity_w))
        prev = 22
        for iteration in range(75):
            initial = prev
            day = []
            for rhs, wet in forcing:
                node = rhs + inv[:, 0] * c * prev
                demand = (
                    max(l["indoor_heat_c"], min(l["indoor_cool_c"], node[2])) - node[2]
                ) / inv[2, 2]
                prev = 2 * (node[0] + inv[0, 2] * demand) - prev
                day.append((max(0, -demand), wet, max(0, demand)))
            if abs(prev - initial) < 1e-5:
                break
        days.extend(day)
    peaks = list(map(max, zip(*days)))
    w = b["water"]
    water = (
        1000
        * l["coil_margin"]
        * max(
            max(s + h for s, h, _ in days) / w["cool_delta_k"],
            peaks[2] / w["heat_delta_k"],
        )
        / (w["rho"] * w["cp"])
    )
    return peaks, water, days
