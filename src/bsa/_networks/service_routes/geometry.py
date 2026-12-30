"""Collapse only tangent waypoints. Reserve connector faces before measuring straights."""

from collections import defaultdict
from itertools import combinations
from math import dist, fsum, hypot, isclose

from .grid import TOL


class Excluded(Exception):
    """A candidate-level geometry rejection, distinct from a corrupt routing input."""


def _span(p, q, radius, axis):
    return tuple((min(a, b) - (0 if i == axis else radius), max(a, b) + (0 if i == axis else radius))
                 for i, (a, b) in enumerate(zip(p[:2], q[:2], strict=True)))


def _boxes(grid, tree):
    """Plan rectangles are conservative for a level network at one common height."""
    for node, part in tree["nodes"].items():
        if "connection" in part:
            port = part["connection"]
            bounds = tuple(zip(port["box_min_m"][:2], port["box_max_m"][:2], strict=True))
        else:
            p = grid.xyz[node]
            bounds = _span(p, p, grid.diameter / 2, None)
        yield bounds, {node}, False
    for run in tree["runs"]:
        yield (_span(run["start_m"], run["end_m"], grid.diameter / 2, grid.axis(run["a"], run["b"])),
               {run["a"], run["b"]}, True)


def _gap(a, b):
    dx, dy = (max(lo - end, start - hi) for (lo, hi), (start, end) in zip(a, b, strict=True))
    return max(dx, dy) if dx < 0 and dy < 0 else hypot(max(dx, 0), max(dy, 0))


def clear(grid, trees):
    """Only incident faces at an intentional joint are exempt from the service gap."""
    occupied, reserved, boxes = set(), set(), []
    used_edges, blocked_edges = set(), set()
    for tree in trees:
        points = set(tree["stations"])
        excluded = set(tree["reserved"])
        if points & (occupied | reserved) or occupied & excluded:
            raise Excluded("shared_station_or_keepout")
        for part in tree["nodes"].values():
            for edge in part.get("connection", {}).get("keepout_edges", []):
                blocked_edges.add(tuple(sorted(edge)))
        for run in tree["runs"]:
            path = run["via"]
            used_edges.update(tuple(sorted(pair)) for pair in zip(path, path[1:]))
        if used_edges & blocked_edges:
            raise Excluded("blocked_edge")
        occupied.update(points)
        reserved.update(excluded)
        boxes.extend(_boxes(grid, tree))
    for (a, x, run_a), (b, y, run_b) in combinations(boxes, 2):
        gap = _gap(a, b)
        if gap < -TOL or gap + TOL < grid.gap and not (x & y and (run_a or run_b)):
            raise Excluded("service_clearance")


def _move(grid, start, toward, owner):
    axis, sign = grid.step(start, toward)
    coords = list(grid.xyz[start])
    if "connection" in owner:
        coords[axis] = owner["connection"]["box_max_m" if sign > 0 else "box_min_m"][axis]
    else:
        coords[axis] += sign * grid.diameter / 2
    return coords, abs(coords[axis] - grid.xyz[start][axis])


def _run(grid, nodes, path, flow, minimum):
    a, b = path[0], path[-1]
    p, before = _move(grid, a, b, nodes[a])
    q, after = _move(grid, b, a, nodes[b])
    length = dist(grid.xyz[a], grid.xyz[b])
    if length - before - after < minimum - TOL or length <= before + after:
        raise Excluded("short_straight")
    crossings = grid.crossings(path)
    for cross in crossings:
        if cross["width_m"] + TOL < grid.diameter + 2 * grid.gap:
            raise Excluded("insufficient_crossing_width")
        if min(cross["entry_m"] - before, length - after - cross["exit_m"]) + TOL < grid.gap:
            raise Excluded("fitting_in_wall")
    return dict(a=a, b=b, via=path, start_m=p, end_m=q, axis_length_m=length,
                length_m=dist(p, q), crossings=crossings, **{grid.duty_key: flow})


def tree(grid, source, outlets, flows, minimum):
    """Recover branch faces, elbows, tees and quantities from the selected path union."""
    s = grid.sources[source]
    root = s["node"]
    ends = {grid.terminals[uid]["node"]: grid.terminals[uid] for uid in outlets}
    if root in ends or len(ends) != len(outlets):
        raise Excluded("duplicate_connection")
    incoming, outgoing = {}, defaultdict(list)
    for a, b in sorted(flows):
        if b in incoming or b == root:
            raise ValueError("Unexpected reconvergence in source tree")
        incoming[b] = a
        outgoing[a].append(b)
    if len(outgoing[root]) != 1 or outgoing[root][0] not in s["first_nodes"]:
        raise Excluded("invalid_source_exit")
    stations = set(incoming) | {root}
    if not ends.keys() <= stations:
        raise ValueError("Missing requested terminal")
    reserved = set()
    for item in [s, *ends.values()]:
        reserve = set(item["keepout_nodes"]) - {item["node"]}
        if reserve & stations:
            raise Excluded("blocked_connection")
        reserved.update(reserve)
    nodes = {root: dict(kind="source", connection=s)}
    for k in sorted(incoming):
        a, children = incoming[k], outgoing[k]
        if k in ends:
            if children or a not in ends[k]["last_nodes"]:
                raise Excluded("invalid_terminal_approach")
            nodes[k] = dict(kind="terminal", connection=ends[k])
            q = ends[k][grid.duty_key]
        else:
            if not children or len(children) > 2:
                raise Excluded("unsupported_junction")
            if len({grid.step(k, n) for n in [a, *children]}) != 1 + len(children):
                raise Excluded("overlapping_arms")
            if len(children) == 2:
                nodes[k] = dict(kind="tee")
            elif grid.axis(a, k) != grid.axis(k, children[0]):
                nodes[k] = dict(kind="elbow")
            q = fsum(flows[k, child] for child in children)
        if not isclose(q, flows[a, k], abs_tol=1e-9, rel_tol=0):
            raise ValueError("Path union violates branch continuity")
    runs = []
    for a in nodes:
        for b in outgoing[a]:
            path = [a, b]
            while path[-1] not in nodes:
                path.append(outgoing[path[-1]][0])
            runs.append(_run(grid, nodes, path, flows[a, b], minimum))
    result = dict(source=source, outlets={v["room"]: v["id"] for v in ends.values()},
                  nodes=nodes, stations=sorted(stations), reserved=sorted(reserved),
                  runs=runs, **{grid.duty_key: fsum(t[grid.duty_key] for t in ends.values())})
    clear(grid, [result])
    return result


def asset(node, item):
    """Stable owner ID shared by the native model and the bill."""
    return item["connection"]["id"] if "connection" in item else "J-" + node


def quantities(trees):
    return dict(
        sources=len(trees),
        served_rooms=sum(len(t["outlets"]) for t in trees),
        tees=sum(n["kind"] == "tee" for tree in trees for n in tree["nodes"].values()),
        elbows=sum(n["kind"] == "elbow" for tree in trees for n in tree["nodes"].values()),
        penetrations=sum(len(r["crossings"]) for tree in trees for r in tree["runs"]),
        axis_length_m=fsum(r["axis_length_m"] for tree in trees for r in tree["runs"]),
        straight_length_m=fsum(r["length_m"] for tree in trees for r in tree["runs"]),
    )
