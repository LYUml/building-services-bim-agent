"""Check declared run axes against actual end interfaces. Never create a connection."""

from math import dist, fsum

from .sections import check_section, delta, dot, unit


def _endpoint(ports, point, tolerance, failures, pending):
    # Interior stations cannot stand in for missing endpoints by graph adjacency.
    distances = sorted((dist(p.origin_m, point), p.id) for p in ports if p.origin_m is not None)
    candidates = [(gap, pid) for gap, pid in distances if gap <= tolerance]
    if not candidates:
        if len(distances) < len(ports):
            pending.add("missing_end_position")
        else:
            failures.add("axis_misses_end_port")
        return None, None
    if len(candidates) > 1:
        pending.add("ambiguous_end_port")
        return None, None
    gap, pid = candidates[0]
    return next(p for p in ports if p.id == pid), gap


def _section(a, b, size, straight, failures, pending):
    bad, unknown = [], []
    check_section(a, b, size, bad, unknown, check_roll=straight)
    failures.update(bad)
    pending.update(unknown)


def inspect_run(element, *, joint_tolerance_m, size_tolerance_m):
    """Grade end positions and section consistency independently of the two adjoining joints."""
    failures, pending = set(), set()
    pts, ports = element.axis_m, element.ports
    if not pts:
        pending.add("missing_run_axis")
    if element.length_m is None:
        pending.add("missing_run_length")
    if len(ports) < 2:
        pending.add("missing_run_ports")
    if len({p.service for p in ports if p.service is not None}) > 1:
        failures.add("multiple_run_services")
    if any(p.service is None for p in ports):
        pending.add("missing_run_service")
    if len({p.system for p in ports if p.system is not None}) > 1:
        failures.add("multiple_run_systems")

    straight = element.role in ("duct", "pipe") and len(pts) == 2
    chord = dist(pts[0], pts[-1]) if pts else None
    length = fsum(dist(a, b) for a, b in zip(pts, pts[1:])) if pts else None
    if pts and (not chord or any(a == b for a, b in zip(pts, pts[1:]))):
        failures.add("degenerate_run_axis")
    if chord and element.length_m is not None:
        # Each measured endpoint can differ by at most the caller's joint tolerance.
        # Curved or flexible runs may be longer than the chord between the two ends.
        if chord - element.length_m > 2 * joint_tolerance_m:
            failures.add("length_shorter_than_chord")
        if straight and element.length_m - chord > 2 * joint_tolerance_m:
            failures.add("straight_length_disagrees")
    ends = []
    if chord and len(ports) >= 2:
        for position in (pts[0], pts[-1]):
            p, gap = _endpoint(ports, position, joint_tolerance_m, failures, pending)
            ends.append(dict(port_id=p.id if p else None, gap_m=gap))
        _interfaces(element, ends, straight, size_tolerance_m, failures, pending)
    return dict(
        straight=straight,
        axis_polyline_m=length,
        chord_m=chord,
        measured_length_m=element.length_m,
        ends=ends,
        failures=sorted(failures),
        pending=sorted(pending),
    )


def _interfaces(element, ends, straight, tolerance, failures, pending):
    ports = {p.id: p for p in element.ports}
    a, b = (ports.get(row["port_id"]) for row in ends)
    if not a or not b:
        return
    if a.id == b.id:
        failures.add("same_port_at_both_ends")
        return
    _section(a, b, tolerance, straight, failures, pending)
    if not straight:
        if len(ports) > 2:
            pending.add("unresolved_interior_station")
        return
    tangent = unit(delta(element.axis_m[-1], element.axis_m[0]))
    for p, sign in ((a, -1), (b, 1)):
        if not p.normal:
            pending.add("missing_end_normal")
        elif sign * dot(unit(p.normal), tangent) < 0.999999:
            failures.add("end_normal_off_axis")
    for p in element.ports:
        if p.id not in (a.id, b.id):
            # The trunk station carries the host section. Its branch peer can be smaller.
            _section(a, p, tolerance, True, failures, pending)
