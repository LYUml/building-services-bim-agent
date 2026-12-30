"""Independently reconcile saved native axis lengths and locations in world millimetres."""

from math import dist, fsum


def inspect(level, document):
    lines = [line for line in document.modelspace() if line.dxf.layer == "M-OA-AXIS"]
    runs = level.runs
    if len(lines) != len(runs) or any(line.dxftype() != "LINE" for line in lines):
        raise ValueError("Missing measured outdoor air axes in DXF")
    errors = []
    lengths = []
    for line, run in zip(lines, runs, strict=True):
        a, b = (line.dxf.start, line.dxf.end)
        lengths.append(dist(a, b) / 1000)
        for actual, expected in zip((a, b), run.axis_m, strict=True):
            errors.append(dist(actual, (expected[0] * 1000, expected[1] * 1000, 0)))
    if max(errors) > 1e-5 or abs(fsum(lengths) - fsum(run.length_m for run in runs)) > 1e-7:
        raise ValueError("DXF duct axes disagree with the IFC projection")
    return dict(checked_axes=len(lines), maximum_error_mm=max(errors), measured_length_m=fsum(lengths))
