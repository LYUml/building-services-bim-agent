"""Independently recover sampling coordinates and value bands from the native DXF."""

from math import dist, fsum, isclose

from .plan import samples


def inspect(book, view, document):
    expected = samples(book, view)
    points = [entity for entity in document.modelspace() if entity.dxf.layer.startswith("E-POINT-")]
    if len(points) != len(expected):
        raise ValueError("Missing or extra daylight point in DXF")
    areas = {}
    error = 0
    for e, (sensor, band) in zip(points, expected, strict=True):
        key = e.dxf.layer.removeprefix("E-POINT-")
        if e.dxftype() != "CIRCLE" or key != band.key:
            raise ValueError("Incorrect daylight point or value band in DXF")
        actual = e.ocs().to_wcs(e.dxf.center)
        error = max(error, dist(actual, (sensor.xyz[0] * 1000, sensor.xyz[1] * 1000, 0)))
        areas.setdefault(key, []).append(sensor.area_m2)
    totals = {k: fsum(v) for k, v in areas.items()}
    if error > 1e-5 or not isclose(
        fsum(totals.values()), view.case.geometry["area_m2"], abs_tol=1e-6, rel_tol=0
    ):
        raise ValueError("DXF daylight sensor position or total area differs from the measured room")
    return dict(checked_points=len(points), max_error_mm=error, area_m2_by_band=totals)
