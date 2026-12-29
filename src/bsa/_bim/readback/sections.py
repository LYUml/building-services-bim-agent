"""Spatial checks on modelled port faces and duct side takeoffs, in metres."""

from math import dist, hypot

from .model import point


def delta(a, b):
    return tuple(x - y for x, y in zip(a, b, strict=True))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def connector_axes(basis):
    """Validate an orthonormal host basis without guessing the section roll."""
    if not isinstance(basis, (list, tuple)) or len(basis) != 3:
        raise ValueError("Missing or invalid connector axes")
    axes = tuple(point(axis) for axis in basis)
    if any(abs(dot(a, b) - int(i == j)) > 1e-6 for i, a in enumerate(axes) for j, b in enumerate(axes)):
        raise ValueError("Missing or invalid connector axes")
    return axes


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(v):
    length = hypot(*v)
    if not length:
        raise ValueError("Zero length direction")
    return tuple(x / length for x in v)


def check_end_faces(a, b, tolerance, failures, pending):
    if not a.normal or not b.normal:
        pending.append("missing_face_normal")
    elif dot(unit(a.normal), unit(b.normal)) > -0.999999:
        failures.append("normals_not_opposed")
    check_section(a, b, tolerance, failures, pending)


def check_section(a, b, tolerance, failures, pending, *, check_roll=True):
    """Compare end dimensions in the same frame, or record an unresolved roll."""
    if a.shape and b.shape and a.shape != b.shape:
        failures.append("incompatible_shape")
        return
    if not a.size_m or not b.size_m:
        pending.append("missing_section")
        return
    dimensions = b.size_m
    if a.shape in ("rectangular", "oval"):
        if not check_roll or not a.width_axis or not b.width_axis:
            if check_roll:
                pending.append("missing_section_orientation")
            if any(abs(x - y) > tolerance for x, y in zip(sorted(a.size_m), sorted(dimensions), strict=True)):
                failures.append("different_section")
            return
        alignment = abs(dot(unit(a.width_axis), unit(b.width_axis)))
        if alignment < 0.000001:
            dimensions = dimensions[::-1]
        elif alignment < 0.999999:
            failures.append("twisted_section")
    if any(abs(x - y) > tolerance for x, y in zip(a.size_m, dimensions, strict=True)):
        failures.append("different_section")


def tap_gap(duct, station, tap, tolerance, failures, pending):
    """Project a verified interior duct station onto the selected face.

    The station and branch face are different points. A missing frame or a
    non-normal takeoff cannot prove side contact.
    """
    if len(duct.axis_m) != 2 or not station.size_m or not tap.normal:
        pending.append("missing_tap_geometry")
        return None
    a, b = duct.axis_m
    if a == b:
        failures.append("zero_length_host")
        return None
    tangent = unit(delta(b, a))
    location = dot(delta(station.origin_m, a), tangent)
    centre = tuple(coord + location * d for coord, d in zip(a, tangent))
    if not 0 < location < dist(a, b) or dist(centre, station.origin_m) > tolerance:
        failures.append("tap_outside_trunk_axis")
    if abs(dot(tangent, tap.normal)) > 1e-6:
        pending.append("oblique_takeoff")
        return None
    if station.shape == "round":
        depth = station.size_m[0]
    elif station.shape == "rectangular" and station.width_axis:
        if abs(dot(tangent, station.width_axis)) > 1e-6:
            failures.append("invalid_trunk_frame")
            return None
        alignment = abs(dot(station.width_axis, tap.normal))
        if alignment > 0.999999:
            depth = station.size_m[0]
        elif alignment < 1e-6:
            depth = station.size_m[1]
        else:
            pending.append("unresolved_trunk_face")
            return None
    else:
        pending.append("missing_trunk_frame")
        return None
    surface = tuple(coord - depth * direction / 2 for coord, direction in zip(centre, tap.normal))
    if not tap.size_m:
        pending.append("missing_tap_section")
    return dist(surface, tap.origin_m)
