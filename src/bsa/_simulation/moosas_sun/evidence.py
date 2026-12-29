"""Check native workplane, time axis and summaries against independent observations."""

import csv
from math import dist, isclose
from pathlib import Path

import numpy as np

from ..annual_daylight import metrics, schedule
from ..daylight_analysis import grid

CSV = ("sensors.csv", "time_axis.csv", "metrics_points.csv", "metrics_spaces.csv")
ARRAYS = ("illuminance_total.npy", "illuminance_direct.npy")


def _rows(path, headers):
    with path.open("r", encoding="utf8", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        columns = headers.split()
        if next(reader, None) != columns:
            raise ValueError("Unexpected headings in " + path.name)
        for row in reader:
            if len(row) != len(columns):
                raise ValueError("Incomplete native daylight record in " + path.name)
            yield row


def _match(measure, expected, tolerance=1e-10):
    if not isclose(float(measure), expected, abs_tol=tolerance, rel_tol=0):
        raise ValueError("Independent annual daylight check differs from native results")


def coordinates(folder, geometry, height, sensors, occupied):
    axis = _rows(folder / "time_axis.csv", "time_index local_standard_time duration_hours occupied:Space-1")
    for i, (row, active) in enumerate(zip(axis, occupied, strict=True)):
        if row != [str(i), schedule.clock(i).isoformat(), "1", str(int(active))]:
            raise ValueError(f"Local time or occupied flag differs at hour index {i}")
    points = _rows(folder / "sensors.csv", "sensor_id space_id floor_uid x y z nx ny nz represented_area_m2")
    rays = grid.native(geometry, height, (folder / "sensors.pts").read_bytes())
    for row, ray, p in zip(points, rays, sensors, strict=True):
        if row[:3] != [p.key, "Space-1", "face-Space-1-0"] or row[6:9] != ["0", "0", "1"]:
            raise ValueError("Unexpected daylight sensor identity or normal")
        _match(row[9], p.area_m2, 1e-7)
        if not (dist(p.xyz, ray.xyz) <= 1e-6 and dist(tuple(map(float, row[3:6])), ray.xyz) <= 1e-9):
            raise ValueError("Annual sensor coordinates differ from checked grid")


def _check_native(folder, field):
    names = "da cda udi_low udi_useful udi_high direct_exceedance_hours"
    rows = _rows(folder / "metrics_points.csv", "sensor_id space_id " + names)
    for row, p, stats in zip(rows, field.sensors, field.points, strict=True):
        if row[:2] != [p.key, "Space-1"]:
            raise ValueError("Unexpected point in daylight metrics")
        for k, value in zip(names.split(), row[2:], strict=True):
            _match(value, stats[k], 1e-6 if k == "cda" else 1e-10)
    rooms = list(
        _rows(folder / "metrics_spaces.csv", "space_id analysis_area_m2 occupied_hours sda ase status")
    )
    if len(rooms) != 1 or rooms[0][0] != "Space-1" or rooms[0][-1] != "ok":
        raise ValueError("Expected one complete native annual room")
    for name, value in zip(("area_m2", "occupied_hours", "sda", "ase"), rooms[0][1:-1], strict=True):
        _match(value, field.summary[name], 1e-6 if name == "area_m2" else 1e-8)


def _array(path, count):
    with path.open("rb") as stream:
        data = np.load(stream, allow_pickle=False)
        if (
            not isinstance(data, np.ndarray)
            or data.dtype != np.dtype("<f4")
            or data.shape != (count, schedule.HOURS)
            or not data.flags.c_contiguous
            or stream.read(1)
        ):
            raise ValueError("Unexpected annual daylight value dimensions, order or units")
    return data


def assess(folder: Path, geometry, sensors, occupied, settings):
    coordinates(folder, geometry, settings["workplane_height_m"], sensors, occupied)
    total, direct = (_array(folder / name, len(sensors)) for name in ARRAYS)
    field = metrics.assess(sensors, total, direct, occupied, settings["thresholds"])
    _check_native(folder, field)
    return field, total, direct
