"""Constrained radial branch search, generalized from a BSA-assisted design session.

The archived development sources and adaptation decisions are recorded in
docs/REUSE_SURVEY.md. Only geometry and the active brief determine candidates.
"""

from collections import defaultdict
import itertools
import math
import numpy as np
import networkx as nx
import shapely
from shapely.geometry import Point, LineString
from shapely.geometry.polygon import orient
from shapely.ops import unary_union, nearest_points

from . import routes, spaces


def polygons(g):
    if g.geom_type == "Polygon" and not g.is_empty:
        yield g
    elif hasattr(g, "geoms"):
        for sub in g.geoms:
            yield from polygons(sub)


def point_grid(region, dx):
    minx, miny, maxx, maxy = region.bounds
    if not np.all(np.isfinite([minx, miny, maxx, maxy])):
        return np.empty((0, 2))
    x, y = np.meshgrid(np.arange(minx, maxx, dx), np.arange(miny, maxy, dx))
    xy = np.column_stack((x.ravel(), y.ravel()))
    return xy[shapely.contains_xy(region, xy)]


def reflex_nodes(space, simplify):
    output = []
    for p in polygons(space.simplify(simplify, preserve_topology=True)):
        p = orient(p, sign=1.0)
        for r in [p.exterior, *p.interiors]:
            v = np.array(r.coords)[:-1]
            incoming, outgoing = v - np.roll(v, 1, axis=0), np.roll(v, -1, axis=0) - v
            cross = incoming[:, 0] * outgoing[:, 1] - incoming[:, 1] * outgoing[:, 0]
            output.extend(v[cross < -1e-10])
    return np.array(output).reshape(-1, 2)


def lines_covered(region, a, b):
    if not len(a):
        return np.zeros(0, dtype=bool)
    return shapely.covers(region, shapely.linestrings(np.stack((a, b), axis=1)))


def route(
    allowed,
    hub,
    targets,
    bore,
    occupied,
    *,
    spacing=None,
    strict=True,
    preferred=None,
    min_spacing=0.9,
):
    radius = bore * 0.0005 + 0.009
    # Margin absorbs rounded coordinates and discretization of curved boundaries.
    gap = 0.006 if strict else 0.0015
    roomspace = allowed.buffer(-(radius + gap))
    prior = [line.buffer(r + radius + 0.003, quad_segs=8) for line, r in occupied]
    outer = roomspace.difference(unary_union(prior)) if prior else roomspace
    if outer.is_empty or not math.isfinite(outer.area):
        return None
    hubpoint = Point(hub)
    space = outer.difference(hubpoint.buffer(0.385, quad_segs=12))
    region = space.buffer(1e-7)
    shapely.prepare(region)
    delta = targets - hub
    d_hub = np.linalg.norm(delta, axis=1)
    terminal_mask = d_hub >= (0.805 if strict and spacing is not None else 0.615)
    terminal_mask &= shapely.intersects_xy(region, targets)
    if spacing:
        distances = np.linalg.norm(targets[:, None, :] - spacing, axis=2)
        terminal_mask &= np.all(distances >= min_spacing + 0.002, axis=1)
    targets = targets[terminal_mask]
    if not len(targets):
        return None

    # An unobstructed radial path has no bends and uses its projected port.
    diff = targets - hub
    dist = np.linalg.norm(diff, axis=1)
    ports = hub + 0.410 * diff / dist[:, None]
    direct = lines_covered(region, ports, targets)
    if np.any(direct):
        candidates = np.flatnonzero(direct)
        score = (
            dist
            if preferred is None
            else dist + 0.30 * np.linalg.norm(targets - preferred, axis=1)
        )
        i = candidates[np.argmin(score[candidates])]
        return [ports[i].tolist(), targets[i].tolist()]

    # Visibility graph through inward corners of the route envelope.
    corners = (
        reflex_nodes(space.buffer(-0.019, quad_segs=2, join_style="bevel"), 0.014)
        if strict
        else reflex_nodes(space.buffer(-0.006, quad_segs=2), 0.004)
    )
    corners = corners[shapely.intersects_xy(region, corners)]
    if len(corners) > 180:
        corners = corners[:: math.ceil(len(corners) / 180)]
    nodes = np.unique(np.vstack((corners, targets)).round(8), axis=0)
    region = space.buffer(2e-7)
    shapely.prepare(region)
    end_indices = [int(np.argmin(np.linalg.norm(nodes - t, axis=1))) for t in targets]
    source, sink = len(nodes), len(nodes) + 1
    graph = nx.DiGraph()
    graph.add_nodes_from(range(len(nodes) + 2))
    a, b = np.triu_indices(len(nodes), k=1)
    distance = np.linalg.norm(nodes[a] - nodes[b], axis=1)
    keep = np.flatnonzero(distance > 0.00001)
    a, b, distance = a[keep], b[keep], distance[keep]
    visible = lines_covered(region, nodes[a], nodes[b])
    for i, j, d in zip(a[visible], b[visible], distance[visible]):
        graph.add_edge(int(i), int(j), weight=float(d + 0.40))
        graph.add_edge(int(j), int(i), weight=float(d + 0.40))
    angles = np.linspace(0, 2 * math.pi, 48, endpoint=False)
    common = hub + 0.410 * np.column_stack((np.cos(angles), np.sin(angles)))
    common = common[shapely.intersects_xy(region, common)]
    diff = nodes - hub
    dist = np.linalg.norm(diff, axis=1)
    radial = hub + 0.410 * diff / np.maximum(dist, 0.001)[:, None]
    radial_ok = (dist > 0.411) & lines_covered(region, radial, nodes)
    ports = {}
    for i in np.flatnonzero(radial_ok):
        graph.add_edge(source, int(i), weight=float(dist[i] - 0.410))
        ports[int(i)] = radial[i]
    missing = np.flatnonzero((~radial_ok) & (dist > 0.392))
    if len(common) and len(missing):
        a = np.tile(common, (len(missing), 1))
        b = np.repeat(nodes[missing], len(common), axis=0)
        visible = lines_covered(region, a, b).reshape(len(missing), len(common))
        for i, valid in zip(missing, visible):
            if np.any(valid):
                candidates = common[valid]
                lengths = np.linalg.norm(nodes[i] - candidates, axis=1)
                k = int(np.argmin(lengths))
                graph.add_edge(source, int(i), weight=float(lengths[k]))
                ports[int(i)] = candidates[k]
    for i in end_indices:
        penalty = (
            0.0 if preferred is None else 0.30 * np.linalg.norm(nodes[i] - preferred)
        )
        graph.add_edge(i, sink, weight=float(penalty))
    try:
        path = nx.shortest_path(graph, source, sink, weight="weight")[1:-1]
    except nx.NetworkXNoPath:
        return None
    path_points = np.vstack((ports[path[0]], nodes[path]))
    simplified = [path_points[0]]
    i = 0
    while i < len(path_points) - 1:
        choices = np.flatnonzero(
            lines_covered(
                region,
                np.repeat(path_points[i : i + 1], len(path_points) - i - 1, axis=0),
                path_points[i + 1 :],
            )
        )
        i = i + 1 + int(choices[-1]) if len(choices) else i + 1
        simplified.append(path_points[i])
    return np.array(simplified).tolist()


def adjacency(a, b, allowed, separators):
    ap, bp = a["p"], b["p"]
    if ap.distance(bp) > 0.42:
        return {}
    polys = list(polygons(ap))
    open_passage, proposed = [], []
    for poly in polys:
        for ring in [poly.exterior, *poly.interiors]:
            coords = np.array(ring.coords)
            for x, y in zip(coords, coords[1:]):
                segment = y - x
                L = np.linalg.norm(segment)
                if L < 0.15:
                    continue
                n = math.ceil(L / 0.08)
                samples = x + ((np.arange(n) + 0.5) / n)[:, None] * segment
                line_options = []
                for xy in samples:
                    p = Point(xy)
                    distance = p.distance(bp)
                    if distance > 0.42:
                        line_options.append(None)
                        continue
                    q = nearest_points(p, bp)[1]
                    bridge = LineString([p, q]) if distance > 1e-8 else p
                    test = bridge.buffer(0.011)
                    if not allowed.covers(test):
                        line_options.append(None)
                        continue
                    walls = [e["id"] for e in separators if e["p"].intersects(test)]
                    midpoint = (
                        bridge.interpolate(0.5, normalized=True)
                        if distance > 1.0e-8
                        else p
                    )
                    line_options.append((distance, midpoint.coords[0], walls))

                def add_runs(mask, dest):
                    for valid, group in itertools.groupby(
                        zip(mask, line_options), key=lambda value: value[0]
                    ):
                        nodes = [node for _, node in group]
                        width = len(nodes) * L / n
                        if not valid or width < 0.62:
                            continue
                        distance, xy, walls = nodes[len(nodes) // 2]
                        dest.append(
                            dict(
                                xy=list(xy),
                                span_m=width,
                                gap_m=distance,
                                wall_ids=walls,
                            )
                        )

                add_runs(
                    [v is not None and v[0] < 0.040 and not v[2] for v in line_options],
                    open_passage,
                )
                add_runs([v is not None for v in line_options], proposed)
    candidates = sorted(
        open_passage or proposed, key=lambda c: (-c["span_m"], c["gap_m"])
    )
    if not candidates:
        return {}
    best = candidates[0]
    best["open"] = bool(open_passage)
    return best


def zone_targets(rooms, air):
    result = {}
    for r in rooms:
        p = r["p"].buffer(-air["edge_m"] - 0.004)
        if p.is_empty:
            continue
        lo, bot, hi, top = p.bounds
        grid = point_grid(p, max(0.29, max(hi - lo, top - bot) / 22))
        result[r["id"]] = grid
    return result


def takeoffs(hub, area, jobs, coils, loads, grid, brief, reverse):
    by_role = defaultdict(list)
    for j in jobs:
        by_role[j["service"]].append(j)
    for r in loads:
        pts = [spaces.xy(p) for p in coils[r["id"]]]
        by_role["F"].append(
            dict(
                room=r["id"],
                service="F",
                flow=r["water_ls"],
                bore_mm=routes.size(r["water_ls"], True, brief["water"]),
                end=min(pts, key=lambda v: math.dist(hub, v)),
                candidates=pts,
            )
        )
    result = []
    errors = []
    for role, group in by_role.items():
        occupied = []
        seen = defaultdict(list)
        for j in sorted(group, key=lambda j: math.dist(hub, j["end"]), reverse=reverse):
            key = j["room"]
            anchor = np.array(j["end"])
            if role == "F":
                targets = np.array(j["candidates"])
            else:
                pts = grid.get(key, np.empty((0, 2)))
                distances = np.linalg.norm(pts - anchor, axis=1)
                pts = pts[distances <= 2.85]
                pts = pts[np.argsort(np.linalg.norm(pts - hub, axis=1))[:42]]
                targets = np.vstack((anchor, pts))
            path = None
            for tight in (True, False):
                path = route(
                    area,
                    np.array(hub),
                    targets,
                    j["bore_mm"],
                    occupied,
                    preferred=anchor if role != "F" else None,
                    spacing=seen[key] if role != "F" else None,
                    strict=tight,
                    min_spacing=brief["air"]["spacing_m"],
                )
                if path:
                    break
            if not path:
                errors.append(key + " " + role + " no clear route")
                continue
            seen[key].append(path[-1])
            occupied.append((LineString(path), j["bore_mm"] * 0.0005 + 0.009))
            r = dict(
                room=key,
                service=role,
                points=path,
                flow=j["flow"],
                bore_mm=j["bore_mm"],
            )
            if role != "F":
                r.update(
                    reference_xy=anchor.tolist(),
                    shift_m=round(math.dist(anchor, path[-1]), 3),
                )
            r.update(routes.resistance(r, brief))
            result.append(r)
            if role == "F":
                result.append(dict(r, service="R"))
    metrics = routes.score(result, brief, errors)
    c = metrics["critical_pa"]
    merit = (
        metrics["length_m"]
        + 0.35 * metrics["cost_index"]
        + 0.4 * metrics["turns"]
        + 0.05 * (c["S"] + c["E"])
        + 0.0004 * c["water"]
    )
    return dict(
        hub=hub,
        order="far" if reverse else "near",
        objective=round(merit, 4),
        **metrics,
    ), result


def proposals(choices, area, rooms, jobs, coils, loads, b):
    grid = zone_targets(rooms, b["air"])
    result = []

    def key(option):
        return len(option[0]["failures"]), option[0]["objective"]

    for hub in choices:
        opt = takeoffs(hub, area, jobs, coils, loads, grid, b, False)
        if opt[0]["failures"] or opt[0]["turns"]:
            opt = min(
                opt, takeoffs(hub, area, jobs, coils, loads, grid, b, True), key=key
            )
        result.append(opt)
    return sorted(result, key=key)
