"""Connect the measured pane register to checked daylight and airflow results."""

from math import dist, fsum, isclose, isfinite
from statistics import fmean


def _agree(a, b, what):
    if not isclose(a, b, rel_tol=1e-9, abs_tol=1e-7):
        raise ValueError("Study and observation disagree on " + what)


def sensors(room, grid, summary, sky):
    from shapely import Point, Polygon

    floor = Polygon([p[:2] for p in room["loops_m"][0]])
    points = []
    positions = set()
    for i, row in enumerate(grid, 1):
        x, y, z, lux = (float(row[k]) for k in ("x_m", "y_m", "z_m", "illuminance_lux"))
        if (
            not all(map(isfinite, (x, y, z, lux)))
            or lux < 0
            or not floor.contains(Point(x, y))
            or (x, y) in positions
        ):
            raise ValueError("Invalid daylight grid position or illuminance")
        _agree(z - room["floor_m"], summary["workplane_above_floor_m"], "workplane height")
        positions.add((x, y))
        points.append(dict(sensor=f"S{i:02d}", x_m=x, y_m=y, z_m=z, illuminance_lux=lux))
    if not points or len(points) != summary["point_count"]:
        raise ValueError("Incomplete daylight grid")
    values = [p["illuminance_lux"] for p in points]
    for k, value in (
        ("minimum_lux", min(values)),
        ("mean_lux", fmean(values)),
        ("maximum_lux", max(values)),
        ("daylight_factor_percent", 100 * fmean(values) / sky["diffuse_horizontal_lux"]),
    ):
        _agree(value, summary[k], k)
    return points


def paths(room, request, air):
    geometry = request["geometry"]
    controls = {item["uid"]: item for item in request["scenario"]["windows"]}
    openings = geometry["openings"]
    if not air["converged"]:
        raise ValueError("Unconverged airflow case")
    items = []
    for wall in room["walls"]:
        for pane in wall["panes"]:
            uid = pane["uid"]
            if uid not in openings or uid not in controls or uid not in air["paths"]:
                raise ValueError("Missing glazing path for " + uid)
            unit = openings[uid]
            if unit["face"] != wall["face"] or any(
                dist(p, q) > 1e-7 for p, q in zip(unit["polygon_m"], pane["polygon_m"], strict=True)
            ):
                raise ValueError("Study glass differs from measured corners: " + uid)
            _agree(unit["area_m2"], pane["area_m2"], uid + " area")
            spec, flow = controls[uid], air["paths"][uid]
            _agree(spec["pressure_pa"], flow["applied_pa"], uid + " applied pressure")
            items.append(
                dict(
                    mark=pane["mark"],
                    uid=uid,
                    view=wall["view"],
                    glass_m2=pane["area_m2"],
                    fraction=spec["open_area_fraction"],
                    opening_m2=flow["opening"]["area_m2"],
                    applied_pa=flow["applied_pa"],
                    differential_pa=flow["differential_pa"],
                    inflow_m3_h=flow["inflow_m3_h"],
                    outflow_m3_h=flow["outflow_m3_h"],
                )
            )
    if set(openings) != set(controls) or len(items) != len(controls):
        raise ValueError("Glazing register differs from study openings")
    for k in ("inflow_m3_h", "outflow_m3_h"):
        _agree(fsum(item[k] for item in air["paths"].values()), air[k], k)
    return items
