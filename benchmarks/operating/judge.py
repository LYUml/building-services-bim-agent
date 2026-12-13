"""Independent receiver volumes and low-flow screens. No BSA imports."""

import math
from pathlib import Path
import runpy
from statistics import mean

import numpy as np
import shapely as sh

HERE = Path(__file__).resolve().parent
baseline = runpy.run_path(str(HERE.parent / "exposure/judge.py"))["review"]


def prism_range(e, point):
    horizontal = sh.Point(point[:2]).distance(sh.from_wkt(e["wkt"]))
    drop = max(0, e["z"] - point[2], point[2] - e["z"] - e["h"])
    return math.hypot(horizontal, drop)


def peak(energies):
    return max(
        10 * math.log10(math.fsum(10 ** (value / 10) for value in items.values()))
        for items in energies.values()
    )


def reduced(z, item, choice, stations, b):
    p = sh.from_wkt(z["wkt"])
    curve = (
        b["tms20"]["rows"]
        if item["terminal"] == "TMS20"
        else b["products"]["tmra"][str(item["mm"])]
    )
    speeds = b["cooling_speeds_lps"][item["indoor"]]
    f = min(speeds) / 0.4719474432
    if not curve[0][0] <= f <= curve[-1][0]:
        raise ValueError("Unverified low flow")
    rad = 0.3048 * np.interp(f, [q[0] for q in curve], [q[3] for q in curve])
    a, c, x, y = p.bounds
    pts = np.array(
        [
            (i, j)
            for i in np.arange(a + 0.06, x, 0.12)
            for j in np.arange(c + 0.06, y, 0.12)
        ]
    )
    pts = pts[sh.within(sh.points(pts), p)]
    u, v = stations[choice["mount"]]["along"]
    shift = b["split"]["setout_tolerance_m"]
    out = []
    for offset in (-shift, 0, shift):
        start = np.array(item["supply"]) + np.array([-v, u]) * offset
        distances = np.rint(1e6 * np.linalg.norm(pts - start, axis=1))
        visible = sh.covered_by(
            sh.linestrings(np.stack([pts, np.broadcast_to(start, pts.shape)], axis=1)),
            p.buffer(0.00001),
        )
        out.append(float(np.mean(visible & (distances <= round(1e6 * rad)))))
    return out


def review(m, b, p, hashes):
    cfg = b["split"]
    if not (cfg["whole_window"] and cfg["low_tap_reach"]):
        raise ValueError("Missing project scenarios")
    result = baseline(m, b, p, hashes)
    if "details" not in result:
        return result
    errors = result["failures"]
    details = result["details"]
    choices = {q["key"]: q for q in p["choices"]}
    for z in m["zones"]:
        k = z["key"]
        item = details[k]
        low = reduced(z, item, choices[k], m["mounts"][k], b)
        item["low_trials"] = low
        item["worst_low"] = min(low)
        item["score"] = (
            15 * item["worst_clean"]
            + 20 * item["worst_filtered"]
            + 15 * min(low)
            + 15 * min(1, item["t50_loaded_m"] / item["worst_distance_m"])
            + 15 * max(0, 1 - item["length_m"] / 10)
        )
        result["checks"] += 3
    # Do not trust externally provided nearest points, prism dimensions or
    # levels. Recover all window geometry from the source elements.
    original = {e["id"]: e for e in m["elements"] if e["kind"] == "WINDOW"}
    records = {}
    for w in next(iter(m["receivers"].values())):
        e = original[w["id"]]
        records[e["id"]] = powers = {}
        if w.get("prism") != dict(wkt=e["wkt"], low=e["z"], high=e["z"] + e["h"]):
            errors.append(e["id"] + " receiver bounds")
        result["checks"] += 1
        for k, item in details.items():
            distance = prism_range(e, item["outdoor"])
            result["checks"] += 1
            if distance < cfg["far_field_m"]:
                errors.append(k + " to " + e["id"] + " near field")
            power = b["products"]["devices"][item["indoor"]]["cooling_lwa"]
            powers["O" + k[1:]] = (
                power + 10 * math.log10(cfg["directivity"] / distance**2) - 11
            )
    if set(records) != set(original):
        errors.append("window identity")
    bound = peak(records)
    if bound > cfg["window_dba"]:
        errors.append("whole window acoustic limit")
    result.update(
        centre_peak_dba=result["worst_dba"],
        worst_dba=bound,
        passed=not errors,
        window_levels=records,
        quality=mean(v["score"] for v in details.values())
        + min(20, max(0, cfg["window_dba"] - bound)),
    )
    return result
