"""Air tree calculation adapted from Wenta's Solver.cs, Balancing.cs and Fan.cs.

Copyright (c) 2024 Bartłomiej Tokarzewski, MIT. See wenta.LICENSE and
wenta.json for source revisions, digests and changes. Flows in the tree
are m³/h. Fan curves and fan power use m³/s. Use one pressure basis per tree.
"""

from graphlib import CycleError, TopologicalSorter
import math


def number(v, field, *, positive=False):
    if (
        type(v) not in (float, int)
        or not math.isfinite(v)
        or v < 0
        or (positive and v == 0)
    ):
        raise ValueError("Invalid " + field)
    return v


def propagate(root, links, terminals):
    """Direct each duct away from the root, reversing extract arcs first."""
    if not terminals or not links or root in terminals:
        raise ValueError("A root, ducts and separate terminal duties are required")
    order = TopologicalSorter()
    order.add(root)
    parent = {}
    internal = set()
    for edge, (src, dst) in links.items():
        if dst in parent or dst == root:
            raise ValueError("Duplicate feed or reversed duct " + edge)
        parent[dst] = (src, edge)
        internal.add(src)
        order.add(dst, src)
    try:
        topo = tuple(order.static_order())
    except CycleError as exc:
        raise ValueError("Duct cycle") from exc
    if set(topo) - set(parent) != {root}:
        raise ValueError("Disconnected duct network")
    if set(topo) - internal != set(terminals):
        raise ValueError("Terminal inventory or open branch")
    # Wenta PropagateFlowrates. Seed the leaves and sum upstream only once.
    q = dict.fromkeys(topo, 0.0)
    for tag, v in terminals.items():
        q[tag] = number(v, "terminal flow " + tag, positive=True)
    flows = {}
    for tag in reversed(topo[1:]):
        src, d = parent[tag]
        flows[d] = q[tag]
        q[src] += q[tag]
    return topo, parent, flows


def balancing_zeta(total, branch, speed, rho):
    """Return the additional dimensionless loss coefficient in the branch duct."""
    delta = number(total, "index pressure") - number(branch, "path pressure")
    dynamic = (
        number(rho, "density", positive=True)
        * number(speed, "speed", positive=True) ** 2
        / 2
    )
    return max(0, delta) / dynamic


def solve(
    root, links, terminals, ducts, *, fixed_pa, terminal_pa, rho, tolerance_m3h=0.1
):
    """Validate reported duties, then recover the index circuit by predecessors."""
    topo, parent, flows = propagate(root, links, terminals)
    number(tolerance_m3h, "flow tolerance")
    if set(ducts) != set(links) or set(terminal_pa) != set(terminals):
        raise ValueError("Duct or terminal loss inventory")
    dist = {root: number(fixed_pa, "fixed pressure")}
    paths = {}
    for k in topo[1:]:
        src, edge = parent[k]
        record = ducts[edge]
        actual = number(record["q"], "duct flow " + edge, positive=True)
        if abs(flows[edge] - actual) > tolerance_m3h:
            raise ValueError("Upstream flow mismatch " + edge)
        dist[k] = dist[src] + number(record["pa"], "duct loss " + edge)
        if k in terminals:
            dist[k] += number(terminal_pa[k], "terminal loss " + k)
            chain = []
            current = k
            while current != root:
                current, hop = parent[current]
                chain.append(hop)
            paths[k] = list(reversed(chain))
    critical = max(paths, key=dist.__getitem__)
    pressure = dist[critical]
    losses = {k: dist[k] for k in paths}
    trim = {k: pressure - v for k, v in losses.items()}
    zeta = {
        k: balancing_zeta(pressure, v, ducts[paths[k][-1]]["velocity_ms"], rho)
        for k, v in losses.items()
    }
    return dict(
        root=root,
        paths=paths,
        q_m3h=math.fsum(terminals.values()),
        duct_m3h=flows,
        critical=critical,
        required_pa=pressure,
        path_pa=losses,
        balance_pa=trim,
        balance_zeta=zeta,
        damper_settings_verified=False,
    )


def margin(points, q_m3s, required_pa):
    """Linear fan interpolation in m³/s. Return None outside the supported range."""
    return interpolate(points, number(q_m3s, "fan flow"), required_pa)


def interpolate(points, flow, required_pa=0):
    """Use the curve's volume unit for the query. Pressure is always in Pa."""
    number(flow, "curve flow")
    number(required_pa, "required pressure")
    if len(points) < 2:
        raise ValueError("Insufficient pressure curve")
    previous = -1
    for q, p in points:
        if number(q, "curve flow") <= previous:
            raise ValueError("Curve flow must increase")
        number(p, "curve pressure")
        previous = q
    for (q0, p0), (q1, p1) in zip(points, points[1:]):
        if q0 <= flow <= q1:
            return p0 + (flow - q0) / (q1 - q0) * (p1 - p0) - required_pa
    return None


def power_w(q_m3s, pressure_pa, efficiency):
    if number(efficiency, "fan efficiency", positive=True) > 1:
        raise ValueError("Invalid fan efficiency")
    return number(q_m3s, "fan flow") * number(pressure_pa, "fan pressure") / efficiency


def pick_fan(curves, q_m3s, required_pa):
    """Wenta Fan.PickFan. Keep the caller's declared preference order."""
    for index, curve in enumerate(curves):
        reserve = margin(curve, q_m3s, required_pa)
        if reserve is not None and reserve >= 0:
            return index
    return None
