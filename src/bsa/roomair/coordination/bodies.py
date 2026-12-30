"""Prismatic coordination envelopes for a level supply and existing room-air equipment."""

from math import hypot

from shapely import Polygon

from bsa.readback.clearance import Extent, allocation

TOL = 1.0e-7


def _ports(item, outer):
    if not item.ports:
        raise ValueError("Missing supply connectors " + item.uid)
    for p in item.ports:
        if not p.origin_m or p.shape != "round" or not p.size_m or p.size_m[0] > outer + TOL:
            raise ValueError("Supply connector exceeds or lacks a round envelope " + item.uid)


def _joint(item, outer, axis):
    if not item.origin_m or len(item.ports) != {"elbow": 2, "tee": 3}.get(item.fitting):
        raise ValueError("Expected an elbow or tee with measured ports")
    x, y, z = item.origin_m
    u, v, _ = axis
    r = outer / 2
    for p in item.ports:
        px, py, pz = p.origin_m
        dx, dy = px - x, py - y
        if (
            abs(pz - z) > TOL
            or abs(hypot(dx, dy) - r) > TOL
            or min(abs(u * dx + v * dy), abs(u * dy - v * dx)) > TOL
        ):
            raise ValueError("Joint faces do not bound the declared supply reservation " + item.uid)
    outline = Polygon(
        [(x + a * u - b * v, y + a * v + b * u) for a, b in ((-r, -r), (r, -r), (r, r), (-r, r))]
    )
    return Extent(item.uid, item.fitting, outline, z - r, z + r)


def body(item, *, outer=None, axis=None):
    if outer is not None:
        _ports(item, outer)
    if item.role == "fitting" and outer is not None:
        return _joint(item, outer, axis)
    if not item.box and item.role != "duct":
        raise ValueError("Expected room or supply coordination envelope " + item.uid)
    if outer is not None and item.box and min(item.box.size_m) + TOL < outer:
        raise ValueError("Supply connection box smaller than duct reservation")
    return allocation(item, tolerance=TOL, outer_diameter_m=outer)
