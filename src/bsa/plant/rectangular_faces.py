"""Compare rectangular duct connector frames in shared model coordinates.

This compares end profiles. The caller checks position, reciprocal connection,
equipment, system identity, direction and the remainder of the physical route.
"""

import math


def _axis(v):
    if (
        not isinstance(v, (list, tuple))
        or len(v) != 3
        or any(type(x) not in (int, float) or not math.isfinite(x) for x in v)
    ):
        return None
    length = math.hypot(*v)
    if abs(length - 1) > 1e-6:
        return None
    return tuple(x / length for x in v)


def _dot(a, b):
    return math.fsum(x * y for x, y in zip(a, b, strict=True))


def _height(z, x):
    return (
        z[1] * x[2] - z[2] * x[1],
        z[2] * x[0] - z[0] * x[2],
        z[0] * x[1] - z[1] * x[0],
    )


def compare(a, b):
    """Distinguish a quarter turn with transposed dimensions from a twisted joint."""
    if not a.get("shape") or not b.get("shape"):
        return "unknown profile"
    if a["shape"] != "Rectangular" or b["shape"] != "Rectangular":
        return "different shapes"
    if a.get("connector_type") != "End" or b.get("connector_type") != "End":
        return "unknown end faces"
    profiles = []
    for port in (a, b):
        w, h = port.get("width_mm"), port.get("height_mm")
        if any(
            type(s) not in (int, float) or not math.isfinite(s) or s <= 0
            for s in (w, h)
        ):
            return "unknown dimensions"
        z, x = _axis(port.get("normal")), _axis(port.get("width_axis"))
        if not z or not x or abs(_dot(z, x)) > 1e-6:
            return "unknown frame"
        profiles.append((w, h, z, x, _height(z, x)))
    (w, h, z, x, y), (u, v, n, s, t) = profiles
    if _dot(z, n) > -0.999999:
        return "normals not opposed"
    if min(abs(_dot(x, s)), abs(_dot(y, t))) >= 0.999999:
        if abs(w - u) <= 0.01 and abs(h - v) <= 0.01:
            return "aligned"
        return "dimensions differ on parallel axes"
    if min(abs(_dot(x, t)), abs(_dot(y, s))) >= 0.999999:
        if abs(w - v) <= 0.01 and abs(h - u) <= 0.01:
            return "transposed"
        return "dimensions differ across a quarter turn"
    return "incompatible roll"


MATCH = {"aligned", "transposed"}
