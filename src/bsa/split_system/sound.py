"""Point-source screening in dBA. See upstream.json and the bundled licence notices.

Divergence adapted from Pawan Gu, iso9613/propagation.py (MIT, 2026).
dbsum and dbmean adapted from Acoustic Toolbox, acoustic_toolbox/decibel.py (BSD-3-Clause, 2024).
"""

import numpy as np
import shapely as sh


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


def receivers(elements, *, whole=False):
    """Same-level points at the centres of observed window openings."""
    return [
        dict(
            id=p["id"],
            xyz=[*p["p"].centroid.coords[0], p["z"] + p["h"] / 2],
            **(
                dict(prism=dict(wkt=p["wkt"], low=p["z"], high=p["z"] + p["h"]))
                if whole
                else {}
            ),
        )
        for p in elements
        if p["kind"] == "WINDOW"
    ]


def survey_windows(by, level, cfg):
    whole = cfg.get("whole_window", False)
    if type(whole) is not bool:
        raise ValueError("whole_window must be boolean")
    if not cfg.get("all_storeys"):
        return receivers(by[level], whole=whole)
    return [
        dict(w, level=floor)
        for floor, els in by.items()
        for w in receivers(els, whole=whole)
    ]


def receiver_field(windows, cfg):
    """One projection per source and prism. Their maxima need not coincide."""
    xyz = np.asarray([w["xyz"] for w in windows])
    whole = cfg.get("whole_window", False)
    if whole:
        prisms = [w["prism"] for w in windows]
        shapes = sh.from_wkt([q["wkt"] for q in prisms])
        low, high = (np.array([q[k] for q in prisms]) for k in ("low", "high"))
        if not (
            np.all(sh.is_valid(shapes) & (sh.area(shapes) > 0))
            and np.all(np.isfinite(low + high) & (high > low))
        ):
            raise ValueError("Invalid receiver volume")

    def project(point):
        if not whole:
            return xyz
        # Extrusion permits independent minimisation in plan and height.
        # Use the actual footprint, including rotated and recessed glazing.
        links = sh.shortest_line(sh.Point(point[:2]), shapes)
        xy = sh.get_coordinates(sh.get_point(links, -1))
        return np.column_stack((xy, np.clip(point[2], low, high)))

    return project


def review(units, windows, limits):
    if not units or not windows:
        return {"status": "review", "reason": "Receiver or source missing"}
    labels = list(units)
    project = receiver_field(windows, limits)
    positions = [project(units[k]["xyz"]) for k in labels]
    distances, levels = map(
        np.array,
        zip(
            *(
                contribution(
                    units[k]["xyz"],
                    units[k]["cooling_lwa"],
                    positions[j],
                    limits["directivity"],
                )
                for j, k in enumerate(labels)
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
        if limits.get("whole_window"):
            # Evaluate the real simultaneous sum at one common point. The
            # upper bound uses each source's closest point independently.
            loud = int(np.argmax(levels[:, i]))
            point = positions[loud][i]

            def at(location):
                return float(
                    dbsum(
                        [
                            contribution(
                                units[k]["xyz"],
                                units[k]["cooling_lwa"],
                                location,
                                limits["directivity"],
                            )[1]
                            for k in labels
                        ]
                    )
                )

            records[-1].update(
                upper_dba=float(combined[i]),
                centre_dba=at(w["xyz"]),
                sample_xyz=point.tolist(),
                sample_dba=at(point),
                nearest_xyz={k: positions[j][i].tolist() for j, k in enumerate(labels)},
            )
    limit = limits["window_dba"]
    result = dict(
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
    if limits.get("whole_window"):
        result.update(
            whole_window=True,
            centre_peak_dba=max(r["centre_dba"] for r in records),
            sample_peak_dba=max(r["sample_dba"] for r in records),
            scope=result["scope"]
            + " Upper bound sums energy at the closest point per source on each window prism. These points can differ.",
        )
    return result
