"""Room search space, host-neutral candidate ordering and the retained comparison weights."""

import math

import numpy as np
import shapely as sh

from bsa.field import spaces


def available(p, r, obstacles):
    # Ceiling-level columns or wall offsets can cut through a survey room.
    low = r["z"] + r["h"] - 0.44
    keepouts = [
        e
        for e in obstacles
        if e["kind"] in {"WALL", "COLUMN", "WINDOW", "DOOR", "ENTRANCE_DOOR", "WALL_VOID"}
        and e["z"] + e["h"] > low
        and e["z"] < low + 0.44
        and e["p"].intersection(p).area > 1e-6
    ]
    free = p.difference(sh.union_all([e["p"] for e in keepouts])) if keepouts else p
    if free.is_empty or free.area < 1:
        raise ValueError("No free ceiling area")
    return free, sorted(t["id"] for t in keepouts)


def positions(p, radius, span, *, profile=None):
    # Screen a complete service strip including the access envelope on both sides.
    a, b, c, d = p.bounds
    step = max(0.18, max(c - a, d - b) / 39)
    x, y = np.meshgrid(np.arange(a, c, step), np.arange(b, d, step))
    mid = spaces.seed(p)
    x = np.r_[x.ravel(), p.centroid.x, mid.x]
    y = np.r_[y.ravel(), p.centroid.y, mid.y]
    room = p.buffer(-radius, quad_segs=12)
    sh.prepare(room)
    ok = sh.contains_xy(room, x, y)
    x = x[ok]
    y = y[ok]
    if not len(x):
        return
    length, width, ux, uy = spaces.frame(p)
    theta = math.atan2(uy, ux)
    verts = sh.get_coordinates(p)
    for j in range(16):
        w = theta + j * math.pi / 8
        u, v = math.cos(w), math.sin(w)
        a = x - u * span
        b = y - v * span
        valid = sh.contains_xy(room, a, b)
        if not valid.any():
            continue
        sx, sy, rx, ry = x[valid], y[valid], a[valid], b[valid]
        far = np.maximum.reduce([np.hypot(sx - px, sy - py) for px, py in verts])
        score = far + 0.08 * np.hypot(sx - p.centroid.x, sy - p.centroid.y)
        fallback = None
        for i in np.argsort(score, kind="stable")[:16]:
            route = sh.LineString([(sx[i], sy[i]), (rx[i], ry[i])])
            if not room.covers(route):
                continue
            point = [float(round(t, 6)) for t in (sx[i], sy[i], rx[i], ry[i])]
            if profile and not profile.access(p, point):
                if fallback is None:
                    fallback = float(score[i]), point
                continue
            yield float(score[i]), point
            break
        else:
            if fallback is not None:
                yield fallback


def trials(free, device, limits, profile=None):
    radius = max(0.51, limits["terminal_wall_m"], device[7] / 2000 + 0.075) + 0.012
    for span in profile.SPANS_M if profile else (1.72, 1.94, 2.20):
        points = sorted(positions(free, radius, span, profile=profile))
        ranked = [
            (cost, coords, dict(access_both_hands=profile.access(free, coords)) if profile else {})
            for cost, coords in points
        ]
        if profile:
            ranked.sort(key=lambda v: not v[2]["access_both_hands"])
        for cost, coords, checks in ranked[:3]:
            yield cost, span, coords, checks


def score(cost, span, result):
    return (
        cost
        + 0.25 * span
        + 8 * (1 - result["coverage"])
        + 5 * (not result["geometry_screen"])
        + sum(
            0.25 * (q["status"] != "pass") + 0.5 * (1 - q.get("coverage", 0)) for q in result["speed_checks"]
        )
    )
