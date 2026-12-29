"""One overcast-sky Radiance calculation with measured sensor coordinates."""

import csv
import math
from datetime import datetime
from pathlib import Path
from statistics import fmean

from MoosasPy.simulation.radiation import RadianceRunner, RadianceSky
from shapely import Point, from_wkt


def _retain(model, result, folder, output):
    from MoosasPy.simulation.radiation.scene import _daylight_scene

    # Ask the same installed exporter for its optical records. Require its
    # geometry to be the actual suffix passed to oconv, including materials.
    body, optics = _daylight_scene(model)
    scene = (folder / "model.rad").read_text(encoding="ascii")
    if not body or not scene.endswith(body):
        raise ValueError("Optical records do not describe the executed Radiance scene")
    for name, text in (
        ("model.rad", scene),
        ("grid.input", (folder / "grid.input").read_text(encoding="ascii")),
        ("native.rgb", result.commands[-1].stdout),
    ):
        (output / name).write_text(text, encoding="ascii", newline="\n")
    return dict(optics=optics, arguments=list(RadianceRunner._RTRACE_ARGUMENTS))


def run(model, weather, metadata, scenario, geometry, output, *, retain=False):
    settings = scenario["daylight"]
    reference = settings["diffuse_horizontal_lux"]
    sky = RadianceSky(
        datetime.fromisoformat(settings["local_time"]),
        "-c",
        weather.location,
        reference,
        metadata["utc_offset_hours"],
    )
    result = RadianceRunner(model, sky, work_dir=output.parent, timeout_seconds=60).run()
    if len(result.floors) != 1 or len(result.commands) != 3:
        raise ValueError("Expected one daylight workplane and a fully executed Radiance calculation")
    (floor,) = result.floors
    folder = Path(result.workspace.path)
    lines = (folder / "grid.input").read_text(encoding="utf8").splitlines()
    values = list(map(float, floor.illuminances))
    if not values or len(lines) != len(values) or len(lines) != floor.grid_point_count:
        raise ValueError("Insufficient or inconsistent daylight grid")
    shape = from_wkt(geometry["boundary"])
    seen = set()
    heights = []
    with (output / "daylight.csv").open("x", encoding="utf8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("x_m", "y_m", "z_m", "illuminance_lux"))
        for line, lux in zip(lines, values):
            x, y, z, nx, ny, nz = map(float, line.split())
            height = z - geometry["floor_m"]
            if (
                not math.isfinite(lux)
                or lux < 0
                or (nx, ny, nz) != (0, 0, 1)
                or not 0 < height < geometry["height_m"]
                or not shape.contains(Point(x, y))
                or (x, y) in seen
            ):
                raise ValueError("Invalid daylight sensor or illuminance")
            seen.add((x, y))
            heights.append(height)
            writer.writerow((x, y, z, lux))
    if max(heights) - min(heights) > 1e-6:
        raise ValueError("Inconsistent workplane height")
    if not math.isclose(fmean(values) / reference, float(floor.daylight_factor), rel_tol=1e-6, abs_tol=1e-9):
        raise ValueError("Daylight factor differs from grid and reference illuminance")
    return dict(
        point_count=len(values),
        workplane_above_floor_m=heights[0],
        minimum_lux=min(values),
        mean_lux=fmean(values),
        maximum_lux=max(values),
        daylight_factor_percent=100 * fmean(values) / reference,
        warnings=list(result.warnings),
        **(_retain(model, result, folder, output) if retain else {}),
    )
