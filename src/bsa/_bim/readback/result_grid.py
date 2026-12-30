"""Read back horizontal scalar fields in the same metric frame as the model.

A result is never an architectural part. Its support polygons must cover the
room once and each saved face must retain the reading of its own sensor.
"""

from json import dumps
from math import dist, fsum, isclose

from .footprints import polygon
from .model import identifier, number, point

SCHEMA = "bsa.result-grid/1"
TOLERANCE = 1e-7


def _colour(rgb):
    return (
        isinstance(rgb, (list, tuple))
        and len(rgb) == 3
        and all(type(c) is int and 0 <= c <= 255 for c in rgb)
    )


def _patch(row, z, resolution):
    from shapely import Point, Polygon

    x, y, height = point(row["point_m"])
    rings = row["loops_m"]
    if (
        height != z
        or not rings
        or any(len(ring) < 3 for ring in rings)
        or any(abs(point(p)[2] - z) > max(TOLERANCE, resolution) for ring in rings for p in ring)
    ):
        raise ValueError("Result face and sensor must share one workplane")
    footprint = Polygon(rings[0], rings[1:])
    if (
        not footprint.is_valid
        or not footprint.contains(Point(x, y))
        or not isclose(
            footprint.area,
            number(row["area_m2"], positive=True),
            abs_tol=max(1e-9, footprint.length * resolution),
            rel_tol=1e-8,
        )
    ):
        raise ValueError("Invalid result face, sensor position or support area")
    return footprint


def inspect(model, grid, *, resolution=0.0):
    from shapely import union_all

    info = grid["field"]
    if (
        info["schema"] != SCHEMA
        or model.frame != info["frame"]
        or len(model.spaces) != 1
        or model.spaces[0].uid != info["room_uid"]
        or info.get("design_accepted") is not False
    ):
        raise ValueError("Result does not match a single review room and frame")
    space = model.spaces[0]
    floor, _ = polygon(space)
    base = space.loops_m[0][0][2]
    z = number(info["z_m"])
    if not space.height_m or not base < z < base + space.height_m:
        raise ValueError("Result workplane is outside the room")
    rows = grid["cells"]
    keys = {identifier(r["sensor"], "sensor") for r in rows}
    if len(keys) != len(rows) or not 1 <= len(rows) <= 4096:
        raise ValueError("Missing, repeated or unsupported result cell count")
    values = [number(r["value"]) for r in rows]
    if not all(_colour(r["rgb"]) for r in rows):
        raise ValueError("Expected RGB bytes on every cell")
    parts = [_patch(r, z, resolution) for r in rows]
    area = fsum(p.area for p in parts)
    union = union_all(parts)
    tolerance = max(1e-7, floor.area * 1e-9)
    if abs(area - union.area) > tolerance or union.symmetric_difference(floor).area > max(
        tolerance, resolution * floor.length
    ):
        raise ValueError("Workplane faces overlap or differ from the measured room")
    mean = fsum(v * p.area for v, p in zip(values, parts, strict=True)) / area
    return dict(
        cells=len(rows), area_m2=area, minimum=min(values), maximum=max(values), area_weighted_mean=mean
    )


def match_loop(expected, saved, *, tolerance=TOLERANCE):
    if len(expected) != len(saved):
        return None
    # Kernels may change the starting vertex. Winding must agree.
    for i, p in enumerate(saved):
        if dist(p, expected[0]) <= tolerance:
            error = max(dist(q, saved[(i + j) % len(saved)]) for j, q in enumerate(expected))
            if error <= tolerance:
                return error
    return None


def _corners(source, observed, key, tolerance):
    if len(source) != len(observed):
        raise ValueError("Changed result openings on " + key)
    remaining = list(observed)
    for i, ring in enumerate(source):
        # A host may reorder interior rings, never the boundary or its winding.
        for j, candidate in enumerate(remaining if i else remaining[:1]):
            error = match_loop(ring, candidate, tolerance=tolerance)
            if error is not None:
                remaining.pop(j)
                yield error
                break
        else:
            raise ValueError("Result face moved or changed winding on " + key)


def _exact(record):
    # JSON booleans must not compare equal to 0 or 1 in measured quantities.
    return dumps(record, allow_nan=False, sort_keys=True, separators=(",", ":"))


def _data(row):
    return _exact({k: v for k, v in row.items() if k != "loops_m"})


def compare(model, expected, saved, *, resolution=0.0):
    """Check all observed polygon vertices against the recomputed support, by sensor ID."""
    if saved.keys() != expected.keys() or _exact(saved["field"]) != _exact(expected["field"]):
        raise ValueError("Changed result origin, scale or legend")
    if not 0.0 <= number(resolution) <= 1.0e-5:
        raise ValueError("Invalid saved vertex resolution")
    summary = inspect(model, saved, resolution=resolution)
    pending = {r["sensor"]: r for r in saved["cells"]}
    errors = []
    for source in expected["cells"]:
        key = source["sensor"]
        row = pending.pop(key, None)
        if not row or _data(source) != _data(row):
            raise ValueError("Result value, position or colour changed on " + key)
        errors.extend(_corners(source["loops_m"], row["loops_m"], key, max(TOLERANCE, resolution)))
    if pending:
        raise ValueError("Extra result cells in the model")
    return dict(
        **summary,
        max_corner_error_m=max(errors),
        checked_vertices=sum(len(ring) for r in saved["cells"] for ring in r["loops_m"]),
    )
