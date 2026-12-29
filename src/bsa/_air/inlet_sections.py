"""Duct inlet quantities from observed endpoint ports. No extrapolation through branches."""

from collections import Counter
from math import dist, isclose, isfinite

from .readback.topology import Index, joint
from .section_duty import rectangular_area, round_area, velocity

# These are file association tolerances. Project checks use the independent brief.
END_M = 1e-5
AIR = {"supply_air", "return_air", "exhaust_air"}


def _inlet(run):
    if not run.axis_m or dist(run.axis_m[0], run.axis_m[-1]) <= 2 * END_M:
        return None, "axis"
    ends = []
    for p in (run.axis_m[0], run.axis_m[-1]):
        candidates = [v for v in run.ports if v.origin_m and dist(v.origin_m, p) <= END_M]
        if len(candidates) != 1:
            return None, "endpoints"
        ends.append(candidates[0])
    # A side station can be tagged 'in' as well. Only the two axis ends
    # decide which recorded section is used. Never sum tap readings.
    incoming = [p for p in ends if p.direction == "in"]
    if len(incoming) != 1 or any(p.direction is None for p in ends):
        return None, "direction"
    return incoming[0], None


def _area(port):
    if port is None or not port.size_m:
        return None
    try:
        if port.shape == "round":
            area = round_area(*port.size_m)
        elif port.shape == "rectangular":
            area = rectangular_area(*port.size_m)
        else:
            return None
    except OverflowError:
        return None
    return area if isfinite(area) and area > 0 else None


def _review(index, run, port, area):
    key = run.uid, port.id
    if port.service not in AIR or any(p.service and p.service != port.service for p in run.ports):
        return "service"
    if not area:
        return "section"
    if port.flow_l_s is None or port.flow_l_s < 0:
        return "flow"
    peer = index.neighbour.get(key)
    if peer is None:
        return "connection"
    if index.ports[peer].service != port.service:
        return "service"
    if index.ports[peer].direction != "out":
        return "direction"
    pair = joint(index, key, peer, joint_tolerance_m=END_M, size_tolerance_m=END_M)
    # Missing roll does not affect the area of the measured section.
    unresolved = set(pair["pending"]) - {"missing_section_orientation"}
    if pair["failures"] or unresolved or pair["gap_m"] is None:
        return "joint"
    return None


def _row(index, run):
    port, missing = _inlet(run)
    area = _area(port)
    missing = missing or _review(index, run, port, area)
    speed = None
    peer = index.neighbour.get((run.uid, port.id)) if port else None
    upstream = index.ports[peer].flow_l_s if peer else None
    if not missing:
        speed = velocity(port.flow_l_s * 0.001, area)
        if not isfinite(speed) or (port.flow_l_s > 0 and not speed):
            speed, missing = None, "section"
    return dict(
        uid=run.uid,
        mark=run.mark,
        role=run.role,
        port=port.id if port else None,
        origin_m=port.origin_m if port else None,
        service=port.service if port else None,
        direction=port.direction if port else None,
        section=port.shape if port else None,
        size_m=port.size_m if port else (),
        area_m2=area,
        flow_l_s=port.flow_l_s if port else None,
        peer=peer,
        peer_flow_l_s=upstream,
        velocity_m_s=speed,
        withheld=missing,
        measured_length_m=run.length_m,
        port_count=len(run.ports),
    )


def calculate(model):
    items = sorted(
        (e for e in model.elements if e.role in ("duct", "flex_duct")), key=lambda e: (e.mark or "", e.uid)
    )
    if not items:
        return None
    index = Index(model)
    runs = [_row(index, item) for item in items]
    return dict(
        schema="bsa.inlet-sections/1",
        frame=model.frame,
        rows=runs,
        computed=sum(v["velocity_m_s"] is not None for v in runs),
        withheld=dict(sorted(Counter(v["withheld"] for v in runs if v["withheld"]).items())),
        endpoint_limit_m=END_M,
        design_accepted=False,
        scope="Nominal inlet section only. Mean speed is observed port L/s divided by 1000 and by measured section area. No free-area correction, pressure prediction, acceptance limit or assumption of constant flow downstream.",
    )


def summary(data):
    if data is None:
        return {}
    return dict(
        inlet_sections=dict(runs=len(data["rows"]), computed=data["computed"], withheld=data["withheld"])
    )


def compare(original, reopened, changes):
    before, after = original["rows"], (reopened or {}).get("rows", [])

    def match(a, b):
        if any(a[k] != b[k] for k in ("uid", "port", "withheld")):
            return False
        x, y = a["velocity_m_s"], b["velocity_m_s"]
        return x == y or (x is not None and y is not None and isclose(x, y, rel_tol=1e-6, abs_tol=1e-6))

    same = len(before) == len(after) and all(match(a, b) for a, b in zip(before, after, strict=True))
    changes["same_inlet_sections"] = same
    if not same:
        changes["status"] = "changed"
