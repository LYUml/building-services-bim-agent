"""Enumerate permissible centre lines, never assume free space between grid nodes."""

from collections import defaultdict
from itertools import pairwise
from math import ceil, dist, floor

from shapely import STRtree, prepare, union_all

from .crossings import crossing, sweep


class Layer:
    def __init__(self, rooms, obstacles, brief):
        self.brief = brief
        self.rooms = {p.id: p for p in rooms}
        self.obstacles = obstacles
        self.z = rooms[0].z + brief.layer["above_floor_m"]
        self.doors = [p for p in obstacles if p.kind == "DOOR"]
        self.active = [p for p in obstacles if p.meets(self.z, brief.radius)]
        self.tree = STRtree([p.p for p in self.active])
        for p in rooms:
            if abs(p.z - rooms[0].z) > 1e-6 or not p.contains(self.z, brief.radius):
                raise ValueError("Choose one floor and a layer within every space: " + p.id)
            prepare(p.p)
        self.step = brief.layer["grid_step_m"]
        bounds = union_all([p.p for p in rooms]).bounds
        low = [floor(n / self.step) for n in bounds[:2]]
        self.origin = [n * self.step for n in low]
        self.counts = [ceil(n / self.step) - m + 1 for n, m in zip(bounds[2:], low, strict=True)]
        if self.counts[0] * self.counts[1] > 50000:
            raise ValueError("Routing layer exceeds the 50000 node budget")
        self.centres = {}

    def hits(self, p):
        return [self.active[i] for i in self.tree.query(p, predicate="intersects")]

    def points(self):
        for room in self.rooms.values():
            x0, y0, x1, y1 = room.p.bounds
            ix, iy = self.origin
            for i in range(ceil((x0 - ix) / self.step), floor((x1 - ix) / self.step) + 1):
                for j in range(ceil((y0 - iy) / self.step), floor((y1 - iy) / self.step) + 1):
                    xyz = [round(ix + i * self.step, 12), round(iy + j * self.step, 12), self.z]
                    area = sweep(xyz, xyz, self.brief.radius)
                    if room.p.covers(area) and not self.hits(area):
                        if (i, j) in self.centres:
                            raise ValueError("Ambiguous room membership at a routing point")
                        self.centres[i, j] = dict(id=f"n{i:03d}_{j:03d}", xyz_m=xyz, room=room.id)

    def link(self, a, b):
        v, w = a["xyz_m"], b["xyz_m"]
        left, right = self.rooms[a["room"]], self.rooms[b["room"]]
        length = dist(v, w)
        if left == right:
            if abs(length - self.step) > 1e-8:
                return None
            body = sweep(v, w, self.brief.radius)
            if not left.p.covers(body) or self.hits(body):
                return None
            notes = dict(penetrations=[])
        else:
            notes = crossing(self, left, right, v, w)
            if notes is None:
                return None
        return dict(a=a["id"], b=b["id"], length_m=length, **notes)

    def graph(self):
        self.points()
        edges = []
        # Skip blocked cells only at a verified interface, never inside a room.
        for axis in (0, 1):
            groups = defaultdict(list)
            for key, row in sorted(self.centres.items()):
                groups[key[axis]].append(row)
            for group in groups.values():
                for a, b in pairwise(group):
                    if link := self.link(a, b):
                        edges.append(link)
        edges.sort(key=lambda e: (e["a"], e["b"]))
        used = {e[k] for e in edges for k in ("a", "b")}
        return [n for _, n in sorted(self.centres.items()) if n["id"] in used], edges
