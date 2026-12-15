"""Set-out allowance for a weather hood sliding along its straight duct.

The fan, wall opening and other equipment stay fixed. A longer spool consumes
some balancing loss. Re-trimming is required before the fan is commissioned.
"""

import math

from . import sound


def spool(route, tolerance):
    hood = route["entry"]["hood"]
    duct = route["network"]["ducts"]["D" + hood]
    low = duct["m"] - tolerance
    extra = tolerance * duct["gradient"]
    remaining = route["duty"]["balance_pa"] - extra
    if low < 0.15 - 1e-8 or remaining < -1e-8:
        raise ValueError("Insufficient weather spool length or balancing pressure")
    return dict(
        minimum_length_m=low,
        maximum_length_m=duct["m"] + tolerance,
        maximum_extra_pa=extra,
        remaining_balance_pa=remaining,
    )


def worst_sound(survey, sources, moving, cfg, tolerance):
    """Bound loss of distance by the maximum offset from the measured position."""
    results = []
    for w in survey["receivers"]:
        levels = {}
        distances = {}
        for tag, source in sources.items():
            point = w["nearest_xyz"][tag]
            nominal = math.dist(source["xyz"], point)
            lower = nominal - (tolerance if tag in moving else 0)
            if lower < cfg["far_field_m"] - 1e-8:
                raise ValueError("Hood set-out reaches the acoustic near field")
            distances[tag] = lower
            levels[tag] = float(
                source["cooling_lwa"]
                + 10 * math.log10(cfg["directivity"])
                - sound.divergence_attenuation(lower)
            )
        results.append(
            dict(
                id=w["id"],
                level=w["level"],
                distances_m=distances,
                sources_dba=levels,
                upper_dba=float(sound.dbsum(list(levels.values()))),
            )
        )
    worst = max(results, key=lambda row: row["upper_dba"])
    if worst["upper_dba"] > cfg["window_dba"]:
        raise ValueError("Window sound limit under hood set-out")
    return dict(
        critical=worst["id"],
        worst_dba=worst["upper_dba"],
        minimum_distance_m=min(min(r["distances_m"].values()) for r in results),
        receivers=results,
    )


def assess(survey, sources, circuits, cfg, tolerance):
    def position(c, kind):
        return c["network"]["nodes"][c["entry"][kind]]["xyz"][:2]

    intake = [
        position(c, "hood") for c in circuits.values() if c["entry"]["code"] == "S"
    ]
    exhaust = [
        position(c, "hood") for c in circuits.values() if c["entry"]["code"] == "X"
    ]
    hoods = {c["entry"]["hood"] for c in circuits.values()}
    fans = {c["entry"]["fan"] for c in circuits.values()}
    units = [v["xyz"][:2] for tag, v in sources.items() if tag not in hoods | fans]
    weather = min(math.dist(p, q) for p in intake for q in exhaust) - 2 * tolerance
    discharge = min(math.dist(p, q) for p in intake for q in units) - tolerance
    design = cfg["balanced_ventilation"]
    if (
        weather < design["minimum_weather_spacing_m"] - 1e-6
        or discharge < design["minimum_discharge_spacing_m"] - 1e-6
    ):
        raise ValueError("Hood set-out reduces separation below the brief")
    spools = {k: spool(c, tolerance) for k, c in circuits.items()}
    return dict(
        travel_m=tolerance,
        hood_spacing_m=weather,
        discharge_spacing_m=discharge,
        spools=spools,
        least_balance_pa=min(q["remaining_balance_pa"] for q in spools.values()),
        noise=worst_sound(survey, sources, hoods, cfg, tolerance),
        requires_balancing=True,
        field_verified=False,
    )


def governing(noise):
    return noise.get("hood_allowance", {}).get("noise", noise)


def summary(noise):
    if "hood_allowance" not in noise:
        return {}
    a = noise["hood_allowance"]
    return dict(
        hood_allowance=dict(
            travel_m=a["travel_m"],
            hood_spacing_m=a["hood_spacing_m"],
            discharge_spacing_m=a["discharge_spacing_m"],
            least_balance_pa=a["least_balance_pa"],
            peak_dba=a["noise"]["worst_dba"],
            critical=a["noise"]["critical"],
            nearest_m=a["noise"]["minimum_distance_m"],
            field_verified=False,
        )
    )
