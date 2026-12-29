"""Unweighted point statistics and clipped-area quadrature with explicit support."""

from dataclasses import dataclass
from math import fsum, isfinite

from .grid import Sensor


@dataclass(frozen=True)
class Field:
    sensors: tuple[Sensor, ...]
    lux: tuple[float, ...]

    def __post_init__(self):
        if not self.sensors or len(self.lux) != len(self.sensors):
            raise ValueError("Expected one reading at every sensor")
        if len({p.key for p in self.sensors}) != len(self.sensors):
            raise ValueError("Overlapping sensor identifiers")
        if any(v < 0 or not isfinite(v) for v in self.lux):
            raise ValueError("Invalid measured illuminance")
        for p in self.sensors:
            if (p.area_m2 is None) != (self.sensors[0].area_m2 is None) or (
                p.area_m2 is not None and (not isfinite(p.area_m2) or p.area_m2 <= 0)
            ):
                raise ValueError("Inconsistent sensor support areas")

    @property
    def area(self):
        if self.sensors[0].area_m2 is not None:
            return fsum(p.area_m2 for p in self.sensors)
        return None

    def weighted(self, values):
        pairs = zip(self.sensors, values, strict=True)
        return fsum((p.area_m2 or 1) * v for p, v in pairs) / (self.area or len(self.sensors))

    @property
    def mean(self):
        return self.weighted(self.lux)

    def describe(self, reference):
        mean = self.mean
        return dict(
            points=len(self.sensors),
            covered_m2=self.area,
            weighting="area" if self.area is not None else "equal",
            minimum_lux=min(self.lux),
            mean_lux=mean,
            maximum_lux=max(self.lux),
            minimum_to_mean=min(self.lux) / mean if mean > 0 else None,
            daylight_factor_percent=100 * mean / reference,
        )


def relative(a, b):
    return abs(b - a) / max(1, a, b)


def differences(before, after):
    if before.sensors != after.sensors:
        raise ValueError("Only identical sensor coordinates, order and support areas can be paired")
    return tuple(b - a for a, b in zip(before.lux, after.lux, strict=True))


def compare(before, after):
    delta = differences(before, after)
    relative_changes = tuple(relative(a, b) for a, b in zip(before.lux, after.lux, strict=True))
    worst = relative_changes.index(max(relative_changes))
    return dict(
        mean_change_lux=after.mean - before.mean,
        mean_relative_change=relative(before.mean, after.mean),
        mean_absolute_local_change_lux=before.weighted(map(abs, delta)),
        max_point_relative_change=max(relative_changes),
        max_point_sensor=before.sensors[worst].key,
        min_local_change_lux=min(delta),
        max_local_change_lux=max(delta),
    )
