"""Independent area-weighted diagnostics from sensor-by-hour illuminances in lx."""

from dataclasses import dataclass
from math import fsum, isclose, isfinite

import numpy as np

from ..daylight_analysis.grid import Sensor
from .schedule import HOURS


@dataclass(frozen=True)
class Assessment:
    sensors: tuple[Sensor, ...]
    points: tuple[dict, ...]
    summary: dict
    hourly: dict[str, np.ndarray]


def _readings(total, direct, n):
    for array in (total, direct):
        if (
            array.shape != (n, HOURS)
            or array.dtype.kind != "f"
            or not np.isfinite(array).all()
            or np.any(array < 0)
        ):
            raise ValueError("Expected non-negative finite illuminance at every point and hour")
    if np.any(direct > total):
        raise ValueError("Direct illuminance exceeds total illuminance")


def _point(lux, beam, thresholds):
    target = thresholds["da_threshold_lux"]
    low = thresholds["udi_lower_lux"]
    high = thresholds["udi_upper_lux"]
    duration = len(lux)
    below = int(np.count_nonzero(lux < low))
    above = int(np.count_nonzero(lux > high))
    exposed = int(np.count_nonzero(beam > thresholds["ase_threshold_lux"]))
    da = int(np.count_nonzero(lux >= target)) / duration
    return dict(
        da=da,
        cda=float(np.minimum(lux, target).mean() / target),
        udi_low=below / duration,
        udi_useful=(duration - below - above) / duration,
        udi_high=above / duration,
        direct_exceedance_hours=exposed,
        meets_da=da >= thresholds["required_time_fraction"],
        exceeds_duration=exposed > thresholds["ase_hours"],
    )


def assess(sensors, total, direct, occupied, thresholds):
    """Treat partial floor tiles and disjoint pieces according to their actual area."""
    mask = np.asarray(occupied)
    if mask.dtype != np.bool_ or mask.shape != (HOURS,) or not mask.any():
        raise ValueError("Expected a full boolean year with occupied hours")
    if not sensors or len(set(p.key for p in sensors)) != len(sensors):
        raise ValueError("Annual sensor IDs must be unique")
    _readings(total, direct, len(sensors))
    area = [p.area_m2 for p in sensors]
    if any(v is None or not isfinite(v) or v <= 0 for v in area):
        raise ValueError("Each sensor requires a positive area")
    floor = fsum(area)
    points = []
    hourly = {
        k: np.zeros(HOURS, dtype=np.float64)
        for k in (
            "mean_lux",
            "mean_direct_lux",
            "daylit_area_fraction",
            "direct_area_fraction",
            "useful_area_fraction",
        )
    }
    for weight, row, beam in zip(area, total, direct, strict=True):
        light = row.astype(np.float64, copy=False)
        sun = beam.astype(np.float64, copy=False)
        points.append(_point(light[mask], sun[mask], thresholds))
        hourly["mean_lux"] += weight * light
        hourly["mean_direct_lux"] += weight * sun
        hourly["daylit_area_fraction"] += weight * (light >= thresholds["da_threshold_lux"])
        hourly["direct_area_fraction"] += weight * (sun > thresholds["ase_threshold_lux"])
        hourly["useful_area_fraction"] += weight * (
            (light >= thresholds["udi_lower_lux"]) & (light <= thresholds["udi_upper_lux"])
        )
    for v in hourly.values():
        v /= floor

    def average(key):
        return fsum(p[key] * w for p, w in zip(points, area, strict=True)) / floor

    summary = dict(
        points=len(points),
        area_m2=floor,
        occupied_hours=int(mask.sum()),
        sda=average("meets_da"),
        ase=average("exceeds_duration"),
        mean_da=average("da"),
        mean_cda=average("cda"),
        mean_udi_low=average("udi_low"),
        mean_udi_useful=average("udi_useful"),
        mean_udi_high=average("udi_high"),
        mean_direct_exceedance_h=average("direct_exceedance_hours"),
        mean_occupied_lux=float(hourly["mean_lux"][mask].mean()),
        mean_occupied_direct_lux=float(hourly["mean_direct_lux"][mask].mean()),
    )
    for name, value in (
        ("daylit_area_fraction", summary["mean_da"]),
        ("useful_area_fraction", summary["mean_udi_useful"]),
        ("direct_area_fraction", summary["mean_direct_exceedance_h"] / summary["occupied_hours"]),
    ):
        if not isclose(float(hourly[name][mask].mean()), value, rel_tol=0, abs_tol=1e-10):
            raise ValueError("Time and floor weights do not agree")
    return Assessment(tuple(sensors), tuple(points), summary, hourly)
