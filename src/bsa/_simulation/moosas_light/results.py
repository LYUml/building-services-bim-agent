"""Read every Radiance channel independently before computing any statistics."""

import csv
import io
from math import isclose, isfinite

from ..daylight_analysis import grid
from ..daylight_analysis.metrics import Field
from ..moosas_case.review import sensors


def lux(rgb):
    values = []
    for row in rgb.decode("ascii").splitlines():
        red, green, blue = map(float, row.split())
        if any(not isfinite(v) or v < 0 for v in (red, green, blue)):
            raise ValueError("Invalid Radiance irradiance channel")
        values.append(179 * (0.265 * red + 0.670 * green + 0.065 * blue))
    return tuple(values)


def read(inputs, raw, native, room, sky):
    readings = lux(raw["native.rgb"])
    original = Field(inputs["native_checked"], readings)
    rows = csv.DictReader(io.StringIO(raw["daylight.csv"].decode("utf8")))
    checked = sensors(room, rows, native, sky)
    for row, p, value in zip(checked, original.sensors, readings, strict=True):
        if p.xyz != (row["x_m"], row["y_m"], row["z_m"]) or not isclose(
            value, row["illuminance_lux"], rel_tol=1e-10, abs_tol=1e-8
        ):
            raise ValueError("MOOSAS sensor or illuminance differs from the raw Radiance trace")
    fields = dict(native=original)
    for name, points in inputs.items():
        values = lux(raw[name + ".rgb"])
        reverse = name == "refined_reverse"
        if grid.rays(reversed(points) if reverse else points) != raw[name + ".input"]:
            raise ValueError("Incorrect Radiance sensor sequence in " + name)
        fields[name] = Field(points, values[::-1] if reverse else values)
    return fields
