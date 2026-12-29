"""Save support polygons, local hours, monthly averages and paired changes."""

import calendar
from math import fsum

from ..daylight_analysis.tables import csv_bytes
from .schedule import clock


def points(field):
    names = " ".join(field.points[0])
    return csv_bytes(
        "sensor x_m y_m z_m area_m2 support_wkt " + names,
        (
            (p.key, *p.xyz, p.area_m2, p.footprint, *row.values())
            for p, row in zip(field.sensors, field.points, strict=True)
        ),
    )


def hourly(field, occupied):
    return csv_bytes(
        "hour_index local_midpoint occupied " + " ".join(field.hourly),
        (
            (i, clock(i).isoformat(), int(active), *(float(col[i]) for col in field.hourly.values()))
            for i, active in enumerate(occupied)
        ),
    )


def monthly(field, occupied):
    def rows():
        start = 0
        for month in range(1, 13):
            end = start + 24 * calendar.monthrange(2001, month)[1]
            hours = [i for i in range(start, end) if occupied[i]]
            yield (
                month,
                len(hours),
                *(fsum(col[i] for i in hours) / len(hours) for col in field.hourly.values()),
            )
            start = end

    return csv_bytes("month occupied_hours " + " ".join(field.hourly), rows())


def differences(a, b):
    if a.sensors != b.sensors:
        raise ValueError("Daylight changes require matched sensors and support polygons")
    metrics = ("da", "cda", "udi_low", "udi_useful", "udi_high", "direct_exceedance_hours")
    return csv_bytes(
        "sensor x_m y_m z_m area_m2 "
        + " ".join("delta_" + name for name in metrics)
        + " delta_meets_da delta_exceeds_duration",
        (
            (
                p.key,
                *p.xyz,
                p.area_m2,
                *(y[k] - x[k] for k in metrics),
                int(y["meets_da"]) - int(x["meets_da"]),
                int(y["exceeds_duration"]) - int(x["exceeds_duration"]),
            )
            for p, x, y in zip(a.sensors, a.points, b.points, strict=True)
        ),
    )
