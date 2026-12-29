"""Inspect both air paths in a saved unit, including the room return connection."""

from math import dist

from bsa.readback.primitives import straight
from bsa.readback.sections import dot
from bsa.readback.topology import joint

LIMIT_M = 1e-5
FLOW_TOLERANCE_L_S = 0.001


def _face(e, port):
    if not e.box or port.origin_m is None or not port.normal:
        raise ValueError("Missing allocation or collar on " + e.uid)
    a, w, h = e.box.size_m
    sign = 1 if port.direction == "out" else -1
    centre = tuple(x + sign * a * u / 2 for x, u in zip(e.origin_m, e.box.x_axis, strict=True))
    if (
        dist(centre, port.origin_m) > LIMIT_M
        or sign * dot(e.box.x_axis, port.normal) < 0.999999
        or port.size_m[0] > min(w, h) + LIMIT_M
    ):
        raise ValueError("Round project collar does not fit at the allocation face: " + e.uid)


def _port(index, key, service, system, q, diameter):
    e = index.elements[key[0]]
    p = index.ports.get(key)
    if (
        p is None
        or p.direction != key[1]
        or p.service != service
        or p.system != system
        or p.shape != "round"
        or not p.size_m
        or abs(p.size_m[0] - diameter) > LIMIT_M
        or not p.normal
        or p.origin_m is None
    ):
        raise ValueError("Missing or inconsistent branch interface: " + str(key))
    for measured in (e.flow_l_s, p.flow_l_s):
        if measured is None or abs(measured - q) > FLOW_TOLERANCE_L_S:
            raise ValueError("Room circuit duty differs at " + str(key))
    return p


def branch(index, t, *, supply):
    suffix = t["key"][1:]
    source, end = ("U" + suffix, "S" + suffix) if supply else ("R" + suffix, "U" + suffix)
    mark = ("BS" if supply else "BR") + suffix
    system = t["key"] + ("-SA" if supply else "-RA")
    service = "supply_air" if supply else "return_air"
    e = index.elements[mark]
    run = straight(e)
    if (
        not run
        or e.role != "duct"
        or len(e.ports) != 2
        or e.length_m is None
        or abs(e.length_m - run.length) > LIMIT_M
    ):
        raise ValueError("Missing or inconsistent straight duct: " + mark)
    gaps = []
    flows = []
    for left, right in (((source, "out"), (mark, "in")), ((mark, "out"), (end, "in"))):
        if index.neighbour.get(left) != right or index.neighbour.get(right) != left:
            raise ValueError("Unconfirmed branch connection on " + mark)
        for key in (left, right):
            port = _port(index, key, service, system, t["q_lps"], t["diameter_mm"] / 1000)
            flows.append(port.flow_l_s)
            if key[0] != mark:
                _face(index.elements[key[0]], port)
            elif dist(port.origin_m, run.ends[0 if key[1] == "in" else 1]) > LIMIT_M:
                raise ValueError("Run axis disagrees with flow direction on " + mark)
        reading = joint(index, left, right, joint_tolerance_m=LIMIT_M, size_tolerance_m=LIMIT_M)
        if reading["pending"] or reading["failures"]:
            raise ValueError(f"Invalid {service} joint at {mark}: {reading}")
        gaps.append(reading["gap_m"])
    return dict(
        source=source,
        end=end,
        mark=mark,
        diameter_mm=run.size[0] * 1000,
        flow_l_s=flows[0],
        length_m=run.length,
        max_joint_gap_m=max(gaps),
        axis_m=[list(p) for p in run.ends],
    )
