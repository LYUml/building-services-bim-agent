"""Solver-neutral tabular records, in the original frame and point order."""

import csv
import io

from .sensitivity import local


def csv_bytes(headers, records):
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(headers.split())
    writer.writerows(records)
    return output.getvalue().encode("utf8")


def readings(fields):
    return csv_bytes(
        "pass sensor x_m y_m z_m area_m2 illuminance_lux",
        (
            (key, point.key, *point.xyz, point.area_m2, value)
            for key, field in fields.items()
            for point, value in zip(field.sensors, field.lux, strict=True)
        ),
    )


def cells(fields):
    return csv_bytes(
        "grid sensor x_m y_m z_m area_m2 support_wkt",
        (
            (key, p.key, *p.xyz, p.area_m2, p.footprint)
            for key in ("coarse", "refined")
            for p in fields[key].sensors
        ),
    )


def change(base, option):
    return csv_bytes(
        "sensor x_m y_m z_m area_m2 baseline_lux alternative_lux delta_lux reverse_delta_lux combined_order_spread_lux",
        ((p.key, *p.xyz, p.area_m2, *row) for p, *row in local(base, option)),
    )
