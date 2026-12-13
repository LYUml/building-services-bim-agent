"""Point-source screening in dBA. See upstream.json and the bundled licence notices.

Divergence adapted from Pawan Gu, iso9613/propagation.py (MIT, 2026).
dbsum and dbmean adapted from Acoustic Toolbox, acoustic_toolbox/decibel.py (BSD-3-Clause, 2024).
"""

import numpy as np


def divergence_attenuation(distance_m):
    d = np.asarray(distance_m, dtype=float)
    if not np.all(np.isfinite(d) & (d > 0)):
        raise ValueError("Invalid source distance")
    return 20.0 * np.log10(d) + 11.0


def dbsum(levels, axis=None):
    levels = np.asarray(levels, dtype=float)
    if not levels.size or not np.isfinite(levels).all():
        raise ValueError("Missing or invalid levels")
    peak = levels.max(axis=axis, keepdims=True)
    return np.squeeze(peak, axis=axis) + 10.0 * np.log10(
        (10.0 ** ((levels - peak) / 10.0)).sum(axis=axis)
    )


def dbmean(levels):
    """Energy mean of equal-duration sound samples, not source addition."""
    levels = np.asarray(levels, dtype=float)
    if not levels.size or not np.isfinite(levels).all():
        raise ValueError("Missing or invalid levels")
    peak = levels.max()
    return float(peak + 10.0 * np.log10((10.0 ** ((levels - peak) / 10)).mean()))


def contribution(location, power, points, directivity):
    if not 1 <= directivity <= 8:
        raise ValueError("Check point source directivity")
    distance = np.linalg.norm(np.asarray(points) - np.asarray(location), axis=-1)
    return distance, power + 10.0 * np.log10(directivity) - divergence_attenuation(
        distance
    )


def receivers(elements):
    """Same-level points at the centres of observed window openings."""
    return [
        {"id": p["id"], "xyz": [*p["p"].centroid.coords[0], p["z"] + p["h"] / 2]}
        for p in elements
        if p["kind"] == "WINDOW"
    ]


def survey_windows(by, level, cfg):
    if not cfg.get("all_storeys"):
        return receivers(by[level])
    return [dict(w, level=floor) for floor, els in by.items() for w in receivers(els)]


def review(units, windows, limits):
    if not units or not windows:
        return {"status": "review", "reason": "Receiver or source missing"}
    labels = list(units)
    xyz = [w["xyz"] for w in windows]
    distances, levels = map(
        np.array,
        zip(
            *(
                contribution(
                    units[k]["xyz"], units[k]["cooling_lwa"], xyz, limits["directivity"]
                )
                for k in labels
            ),
            strict=True,
        ),
    )
    combined = dbsum(levels, axis=0)
    worst = int(np.argmax(combined))
    records = []
    for i, w in enumerate(windows):
        records.append(
            dict(
                w,
                nearest_m=float(distances[:, i].min()),
                sum_dba=float(combined[i]),
                sources_dba={k: float(levels[j, i]) for j, k in enumerate(labels)},
            )
        )
    limit = limits["window_dba"]
    return dict(
        status="fail"
        if combined[worst] > limit
        else "review"
        if distances.min() < limits["far_field_m"]
        else "pass",
        receivers=records,
        critical=windows[worst]["id"],
        worst_dba=float(combined[worst]),
        margin_db=float(limit - combined[worst]),
        doubled_directivity_dba=float(combined[worst] + 10 * np.log10(2)),
        minimum_distance_m=float(distances.min()),
        scope="All selected outdoor units at nominal cooling power. "
        + (
            "All surveyed storeys."
            if limits.get("all_storeys")
            else "Same-level glazing."
        )
        + " No screening credit. Check reflections, near-field, ambient noise, tones and unobserved neighbours.",
    )
