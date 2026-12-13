"""Radial routes in separate service planes. Pressure is a design-flow budget."""

import math
from itertools import pairwise
from functools import lru_cache

import networkx as nx
import numpy as np
import shapely as sh
from shapely.geometry import Point, LineString
from bsa.network import friction_factor
from .spaces import KEEP_OUT, frame, xy


def envelope(elements, rooms, unit):
    footprint = sh.union_all([e["p"] for e in rooms])
    # Close partition gaps. External air space and neighbouring homes are excluded.
    obstacles = [
        e["p"]
        for e in elements
        if e["kind"] in KEEP_OUT or e["category"] == "area" and e["unit"] != unit
    ]
    return (
        footprint.buffer(0.25, quad_segs=3)
        .buffer(-0.25, quad_segs=3)
        .difference(sh.union_all(obstacles))
    )


def transfers(elements, rooms, duties, air):
    g = nx.DiGraph()
    g.add_nodes_from(["in", "out"])
    doors = []
    for k, (role, v) in duties.items():
        g.add_edge(*(("in", k) if role == "S" else (k, "out")), capacity=v)
    for e in elements:
        if e["kind"] != "DOOR":
            continue
        p = e["p"]
        adj = sorted((p.distance(r["p"]), r["id"]) for r in rooms)
        if len(adj) < 2 or adj[1][0] > 0.07:
            continue
        a, b = adj[0][1], adj[1][1]
        free = frame(p)[0] * air["door_free_mm"] * 0.001 * air["door_ms"] * 3600
        for u, v in ((a, b), (b, a)):
            g.add_edge(
                u, v, capacity=g.get_edge_data(u, v, {}).get("capacity", 0) + free
            )
        doors.append(dict(id=e["id"], rooms=[a, b], capacity_m3h=round(free, 3)))
    flow, cut = nx.minimum_cut(g, "in", "out")
    need = sum(v for role, v in duties.values() if role == "S")
    # Size extra free area on real internal door edges, without assuming approval
    # to modify fire-rated or acoustic doors. No synthetic edge through a wall.
    corrections = []
    improved = flow
    for _ in doors:
        if improved >= need - 0.001 or air["door_ms"] <= 0:
            break
        _, parts = nx.minimum_cut(g, "in", "out")
        edges = [d for d in doors if len(set(d["rooms"]) & parts[0]) == 1]
        if not edges:
            break
        for door in edges:
            a, b = door["rooms"]
            extra = (need - improved) / len(edges)
            for u, v in ((a, b), (b, a)):
                g[u][v]["capacity"] += extra
            corrections.append(
                dict(
                    door=door["id"],
                    additional_free_cm2=math.ceil(
                        extra * 10000 / (3600 * air["door_ms"])
                    ),
                )
            )
        improved = nx.maximum_flow_value(g, "in", "out")
    return dict(
        assumed_door_capacity_m3h=round(flow, 3),
        shortfall_m3h=round(max(0, need - flow), 3),
        doors=doors,
        proposed_openings=corrections,
        remaining_m3h=round(max(0, need - improved), 3),
        upstream_of_cut=sorted(cut[0] - {"in", "out"}),
    )


@lru_cache(maxsize=8192)
def factor(re, roughness):
    if 2000 <= re < 4000:
        # Explicit trial upper envelope in the uncertain transition range.
        high, _ = friction_factor(4000, roughness)
        return max(64 / re, high), "transition allowance"
    return friction_factor(re, roughness)


def section(flow, mm, water, config):
    dia = mm / 1000
    v = flow / (1000 if water else 3600) / (math.pi * dia**2 / 4)
    dyn = config["rho"] * v**2 / 2
    re = v * dia / (1.31e-6 if water else 1.51e-5)
    f, method = factor(re, config["roughness_mm"] / mm)
    return v, dyn, f * dyn / dia, method


def size(flow, water, config):
    for bore in sorted(config["inside_mm"]):
        v, dyn, gradient, method = section(flow, bore, water, config)
        if v <= config["max_velocity_ms"] and (
            not water or gradient <= config["max_pa_m"]
        ):
            return bore
    return max(config["inside_mm"])


def resistance(branch, b):
    water = branch["service"] in ("F", "R")
    cfg = b["water" if water else "air"]
    flow = branch["flow"]
    mm = branch["bore_mm"]
    v, dyn, gradient, method = section(flow, mm, water, cfg)
    pts = branch["points"]
    turns = len(pts) - 2
    length = sum(math.dist(a, c) for a, c in pairwise(pts))
    k = (cfg["fittings_k_per_leg"] if water else cfg["branch_k"]) + turns * b["air"][
        "turn_k"
    ]
    return dict(
        m=round(length, 4),
        turns=turns,
        velocity_ms=round(v, 4),
        pa_m=round(gradient, 4),
        pa=round(gradient * length + dyn * k, 3),
        method=method,
    )


def shortest(domain, start, end):
    """Visibility search between the true containment boundaries, including holes."""
    target = Point(end)
    p = next(
        (
            p
            for p in sh.get_parts(domain)
            if p.geom_type == "Polygon" and p.covers(target) and p.covers(Point(start))
        ),
        None,
    )
    if p is None:
        return
    if p.covers(LineString([start, end])):
        return [start, end]
    # Candidate corners are simplified, but every edge is tested on the full envelope.
    shrink = p.buffer(-0.007, quad_segs=1, join_style="bevel")
    corners = sh.get_coordinates(shrink.simplify(0.024))
    if not len(corners):
        return
    points = np.unique(np.round(corners, 5), axis=0)
    if len(points) > 260:
        points = points[:: math.ceil(len(points) / 260)]
    pts = np.array([start, end, *points])
    sh.prepare(p)
    i, j = np.triu_indices(len(pts), 1)
    ok = sh.covers(p, sh.linestrings(np.stack((pts[i], pts[j]), axis=1)))
    edges = np.linalg.norm(pts[i] - pts[j], axis=1)
    g = nx.Graph()
    g.add_nodes_from([0, 1])
    g.add_weighted_edges_from(zip(i[ok], j[ok], edges[ok]))
    if not nx.has_path(g, 0, 1):
        return
    return pts[nx.shortest_path(g, 0, 1, weight="weight")].tolist()


def distribute(hub, area, jobs, config, reverse=False):
    """Start each run on a separate physical takeoff of the service interface."""
    placed = []
    blocked = []
    occupied = []
    order = sorted(jobs, key=lambda r: math.dist(hub, r["end"]), reverse=reverse)
    for job in order:
        end = job["end"]
        radius = job["bore_mm"] / 2000 + 0.009
        path = None
        if math.dist(hub, end) > 0.56:
            space = area.buffer(-radius - 0.001, quad_segs=2)
            holes = [Point(hub).buffer(0.388, quad_segs=10)]
            holes.extend(
                line.buffer(radius + r + 0.004, quad_segs=3) for line, r in occupied
            )
            space = space.difference(sh.union_all(holes))
            angle = math.atan2(end[1] - hub[1], end[0] - hub[0])
            for degrees in (0, 16, -16, 32, -32, 48, -48, 64, -64, 80, -80):
                theta = angle + math.radians(degrees)
                start = [
                    round(hub[0] + 0.41 * math.cos(theta), 5),
                    round(hub[1] + 0.41 * math.sin(theta), 5),
                ]
                if not space.covers(Point(start)):
                    continue
                path = shortest(space, start, end)
                if path:
                    break
        if not path:
            blocked.append(job["room"] + " " + job["service"] + " no clear route")
            continue
        line = LineString(path)
        occupied.append((line, radius))
        branch = {k: v for k, v in job.items() if k != "end"}
        branch.update(points=path)
        branch.update(resistance(branch, config))
        placed.append(branch)
    return placed, blocked


def score(branches, b, errors):
    air, w = b["air"], b["water"]
    legs = {}
    critical = {"S": 0, "E": 0, "water": 0}
    cost = 0
    for r in branches:
        water = r["service"] in ("F", "R")
        cfg = w if water else air
        if (
            r["velocity_ms"] > cfg["max_velocity_ms"]
            or water
            and r["pa_m"] > w["max_pa_m"]
        ):
            errors.append(r["room"] + " outside size envelope")
        if water:
            legs[r["room"]] = legs.get(r["room"], 0) + r["pa"]
        else:
            k = r["service"]
            critical[k] = max(critical[k], r["pa"] + air["fixed_pa"])
        cost += (r["m"] + 0.5 * r["turns"]) * (r["bore_mm"] / 75) ** 0.6
    critical["water"] = (
        max(legs.values(), default=0) + w["coil_valves_pa"] if legs else 0
    )
    if max(critical["S"], critical["E"]) > air["external_pa"]:
        errors.append("air pressure budget")
    if critical["water"] > w["loop_pa"]:
        errors.append("water pressure budget")
    return dict(
        critical_pa=critical,
        turns=sum(r["turns"] for r in branches),
        length_m=round(sum(r["m"] for r in branches), 3),
        cost_index=round(cost, 4),
        failures=errors,
    )
