"""Select distinct, buildable-in-plan alternatives for vertical connection boxes."""

from collections import defaultdict
from math import dist

from shapely import Point, box

from bsa.field.spaces import seed

from .crossings import sweep


def _options(site, nodes, rooms, size):
    margin = site.brief.layer["clearance_m"]
    dx, dy, dz = [n / 2 for n in size]
    anchors = {k: seed(site.rooms[k].p) for k in rooms}
    for node in nodes:
        key = node["room"]
        if key not in rooms:
            continue
        room = site.rooms[key]
        x, y, z = node["xyz_m"]
        if not room.contains(z, dz + margin):
            continue
        body = box(x - dx, y - dy, x + dx, y + dy)
        keep = box(x - dx - margin, y - dy - margin, x + dx + margin, y + dy + margin)
        if not room.p.covers(keep):
            continue
        if any(p.meets(z, dz + margin) and p.p.intersects(keep) for p in site.obstacles):
            continue
        target = room.p.centroid if room.p.covers(room.p.centroid) else anchors[key]
        yield (
            node,
            body,
            target.distance(Point(x, y)),
            dict(
                room=key,
                node=node["id"],
                box_min_m=[x - dx, y - dy, z - dz],
                box_max_m=[x + dx, y + dy, z + dz],
            ),
        )


def _select(site, nodes, edges, rooms, limit, *, feed, alternatives=()):
    cfg = site.brief.connections
    size = cfg["source_box_m" if feed else "terminal_box_m"]
    options = list(_options(site, nodes, rooms, size))
    index = {n["id"]: n for n in nodes}
    adjacent = defaultdict(list)
    for e in edges:
        adjacent[e["a"]].append(e["b"])
        adjacent[e["b"]].append(e["a"])
    chosen = []
    selected = []
    while options and len(selected) < limit:

        def rank(choice):
            node, _, offset, _ = choice
            # Start centrally. Subsequent locations spread across the residual ceiling.
            separation = min((dist(node["xyz_m"], other) for other in chosen), default=0.0)
            # Prefer distinct location samples. The network solver still
            # checks simultaneous use, including box, port and route conflicts.
            shared = any(
                node["id"] == alt["node"] or node["id"] in alt["keepout_nodes"] for alt in alternatives
            )
            return shared, -separation, offset, node["id"]

        option = min(options, key=rank)
        options.remove(option)
        node, body, _, row = option
        key = row["node"]
        radius = site.brief.radius
        blocked = {
            n["id"]
            for n in nodes
            if n["id"] != key and body.intersects(sweep(n["xyz_m"], n["xyz_m"], radius))
        }
        approach = sorted(k for k in adjacent[key] if k not in blocked)
        if not approach:
            continue
        row["first_nodes" if feed else "last_nodes"] = approach
        row["keepout_nodes"] = sorted(blocked)
        row["keepout_edges"] = [
            [e["a"], e["b"]]
            for e in edges
            if key not in (e["a"], e["b"])
            and not blocked.intersection((e["a"], e["b"]))
            and body.intersects(sweep(index[e["a"]]["xyz_m"], index[e["b"]]["xyz_m"], radius))
        ]
        chosen.append(node["xyz_m"])
        selected.append(row)
    return selected


def candidates(site, nodes, edges):
    brief = site.brief
    rooms = {k for k, p in site.rooms.items() if p.kind in brief.service["source_kinds"]}
    feeds = _select(site, nodes, edges, rooms, brief.connections["source_count"], feed=True)
    terminals = []
    for room in site.rooms.values():
        if room.kind in brief.duties:
            choices = _select(
                site,
                nodes,
                edges,
                {room.id},
                brief.connections["terminals_per_room"],
                feed=False,
                alternatives=feeds,
            )
            for choice in choices:
                terminals.append({**choice, brief.duty_key: brief.duty(room)})
    for label, group in (("s", feeds), ("t", terminals)):
        for i, r in enumerate(group, 1):
            r["id"] = f"{label}{i:03d}"
    return feeds, terminals
