"""Clip an already computed study to measured room equipment without moving its grid."""

import hashlib
from copy import deepcopy

from bsa.readback.clearance import allocation
from bsa.readback.footprints import polygon
from shapely import Polygon, box

from .brief import Brief, canonical
from .connections import candidates
from .crossings import sweep
from .geometry import Axes, Part
from .grid import Layer
from .reach import assess


def profile(row):
    loops = row["loops_m"]
    rings = [[(x, y) for x, y, z in loop] for loop in loops]
    return Part(row["id"], row["kind"], Polygon(rings[0], rings[1:]), loops[0][0][2], row["height_m"])


def align(site, occupied):
    if occupied.frame != site["scope"]["frame"] or not occupied.elements:
        raise ValueError("Require occupied geometry in the original measured frame")
    transform = site["to_model"]
    axes = Axes(*transform["origin_m"][:2], *transform["x_axis"][:2])
    if axes.mapping() != transform or abs(axes.u**2 + axes.v**2 - 1) > 1e-9:
        raise ValueError("Expected a rigid route transform")
    # A frame label alone cannot establish alignment. Every demand space
    # needs an independently measured profile at the same floor elevation.
    actual = {s.uid: s for s in occupied.spaces}
    for row in site["rooms"]:
        ref = profile(row)
        s = actual.get(ref.id)
        if not s or not s.height_m or not s.loops_m:
            raise ValueError("Missing corresponding occupied room " + ref.id)
        measured = axes.local(Part(ref.id, ref.kind, polygon(s)[0], s.loops_m[0][0][2], s.height_m))
        if (
            abs(measured.z - ref.z) > 1e-6
            or abs(measured.h - ref.h) > 1e-6
            or measured.p.boundary.hausdorff_distance(ref.p.boundary) > 1e-6
            or measured.p.symmetric_difference(ref.p).area > ref.p.length * 1e-6
        ):
            raise ValueError("Occupied room boundaries differ: " + ref.id)
    return axes


def _reservations(occupied, axes):
    for item in sorted(occupied.elements, key=lambda x: x.uid):
        p = allocation(item, tolerance=1e-7)
        yield axes.local(
            Part(
                "occupied/" + item.uid, "EXISTING_" + p.kind.upper(), p.footprint, p.bottom, p.top - p.bottom
            )
        )


def _links(raw, layer):
    points = {n["id"]: n["xyz_m"] for n in raw["nodes"]}
    radius = layer.brief.radius

    def hits(a, b):
        return sorted(p.id for p in layer.hits(sweep(points[a], points[b], radius)))

    blocked = {k: others for k in points if (others := hits(k, k))}
    rejected = []
    edges = []
    connected = set()
    for edge in raw["edges"]:
        a, b = edge["a"], edge["b"]
        if refs := hits(a, b):
            rejected.append(dict(a=a, b=b, occupied=refs))
        else:
            edges.append(edge)
            connected.update([a, b])
    isolated = sorted(points.keys() - connected - blocked.keys())
    nodes = [row for row in raw["nodes"] if row["id"] in connected]
    return nodes, edges, dict(blocked_nodes=blocked, blocked_edges=rejected, isolated_nodes=isolated)


def _boxes(raw, layer):
    cfg = layer.brief
    margin = cfg.layer["clearance_m"]
    denied = {"source": {}, "terminal": {}}
    for node in raw["nodes"]:
        room = layer.rooms[node["room"]]
        x, y, z = node["xyz_m"]
        for name, kinds in (("source", cfg.service["source_kinds"]), ("terminal", cfg.duties)):
            if room.kind not in kinds:
                continue
            dx, dy, dz = [n / 2 + margin for n in cfg.connections[name + "_box_m"]]
            footprint = box(x - dx, y - dy, x + dx, y + dy)
            hits = [p.id for p in layer.obstacles if p.meets(z, dz) and p.p.intersects(footprint)]
            if hits:
                denied[name][node["id"]] = sorted(hits)
    return denied


def prune(raw, occupied):
    """Re-evaluate every usable port location. All retained edges belong to the initial graph."""
    if "occupancy" in raw:
        raise ValueError("Apply occupied geometry once to the original site")
    axes = align(raw, occupied)
    site = deepcopy(raw)
    brief = Brief.read(site["brief"])
    profiles = [profile(p) for p in site["rooms"] + site["transit_rooms"]]
    rooms = sorted(profiles, key=lambda p: p.id)
    additions = list(_reservations(occupied, axes))
    if {p.id for p in additions} & {
        p["id"] for p in site["obstacles"] + site["rooms"] + site["transit_rooms"]
    }:
        raise ValueError("Occupied and building identifiers overlap")
    mask = Layer(rooms, additions, brief)
    nodes, edges, excluded = _links(site, mask)
    boxes = _boxes(site, mask)
    layer = Layer(rooms, [profile(o) for o in site["obstacles"]] + additions, brief)
    sources, terminals = candidates(layer, nodes, edges)
    reach, failures = assess(site["rooms"], edges, sources, terminals, site["clearance_m"])
    entries = [dict(**p.row(), in_layer=p.meets(layer.z, brief.radius)) for p in additions]
    report = dict(
        **excluded,
        blocked_box_nodes=boxes,
        original_site_sha256=hashlib.sha256(canonical(raw).encode()).hexdigest(),
        reservation_sha256=hashlib.sha256(canonical(entries).encode()).hexdigest(),
        reservations=len(entries),
        original_counts={k: len(site[k]) for k in ("nodes", "edges", "sources", "terminals")},
        scope="Conservative sweeps and connection boxes at one level. Candidate identifiers belong to the filtered site.",
    )
    site["obstacles"].extend(entries)
    site.update(
        nodes=nodes,
        edges=edges,
        sources=sources,
        terminals=terminals,
        reachability=reach,
        failures=failures,
        occupancy=report,
    )
    return site
