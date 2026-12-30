"""Checked, level, orthogonal routing graph extracted from building evidence."""

from math import dist, isclose

from bsa.optimization.policy import identifier, number

TOL = 1e-7


def _index(rows, label):
    result = {}
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"Missing {label}")
    for item in rows:
        uid = identifier(item["id"], label)
        if uid in result:
            raise ValueError(f"Repeated {label}: {uid}")
        result[uid] = item
    return dict(sorted(result.items()))


def point(p):
    if not isinstance(p, list) or len(p) != 3:
        raise ValueError("Expected three coordinates in metres")
    return tuple(number(x, "coordinate") for x in p)


def _edge(a, b, spec):
    length = number(spec["length_m"], "edge length", positive=True)
    if (sum(abs(v - w) > TOL for v, w in zip(a[:2], b[:2], strict=True)) != 1
            or not isclose(length, dist(a, b), abs_tol=TOL, rel_tol=0)):
        raise ValueError("Expected a straight orthogonal grid edge of measured length")
    walls = spec["penetrations"]
    if not isinstance(walls, list) or any(not str(w).strip() for w in walls):
        raise ValueError("Declare the crossed walls on every routing edge")
    if walls:
        lo, hi = spec["wall_span_m"]
        if not 0 <= number(lo, "wall entry") < number(hi, "wall exit") <= length + TOL:
            raise ValueError("Invalid wall interval on routing edge")
        number(spec["clear_width_m"], "clear opening width", positive=True)
        if not spec["penetration_opening"]:
            raise ValueError("Wall penetrations need an opening reference")


class Grid:
    def __init__(self, site):
        self.site = site
        self.frame = identifier(site["frame"], "coordinate frame")
        self.diameter = number(site["max_outer_diameter_m"], "outer envelope", positive=True)
        self.gap = number(site["clearance_m"], "clearance", minimum=0)
        self.xyz = {k: point(v["xyz_m"]) for k, v in _index(site["nodes"], "node").items()}
        z = number(site["z_m"], "routing level")
        if len(set(self.xyz.values())) != len(self.xyz) or any(abs(p[2] - z) > TOL for p in self.xyz.values()):
            raise ValueError("Unique level grid points required")
        self.links = {}
        neighbours = {k: set() for k in self.xyz}
        for edge in site["edges"]:
            a, b = edge["a"], edge["b"]
            if a not in neighbours or b not in neighbours or (a, b) in self.links:
                raise ValueError("Unknown or duplicate edge")
            _edge(self.xyz[a], self.xyz[b], edge)
            neighbours[a].add(b)
            neighbours[b].add(a)
            self.links[a, b] = self.links[b, a] = edge
        self.adj = {k: tuple(sorted(v)) for k, v in neighbours.items()}
        self.sources = _index(site["sources"], "source")
        self.terminals = _index(site["terminals"], "terminal")
        self.rooms = _index(site["rooms"], "room")
        if self.sources.keys() & self.terminals.keys():
            raise ValueError("Expected distinct source and terminal identities")
        electric = site.get("units", {}).get("electrical") == "kW"
        key = self.duty_key = "electrical_kw" if electric else "flow_l_s"
        for row in (*self.rooms.values(), *self.terminals.values()):
            if set(row).intersection({"flow_l_s", "electrical_kw"}) != {key}:
                raise ValueError("Mixed or missing service units")
        self.demand = {r: number(v[key], r + " " + key, positive=True) for r, v in self.rooms.items()}
        self.outlets = {r: [] for r in self.rooms}
        for uid, t in self.terminals.items():
            if t["room"] not in self.rooms or number(t[key], uid) != self.demand[t["room"]]:
                raise ValueError(f"Unmatched room requirement for {uid}")
            self.outlets[t["room"]].append(uid)
        if not all(self.outlets.values()):
            raise ValueError("A required room has no terminal candidates")
        for kind, candidates in (("first_nodes", self.sources), ("last_nodes", self.terminals)):
            for uid, item in candidates.items():
                p = item["node"]
                directions = item[kind]
                if (p not in self.xyz or not directions or not set(directions) <= set(self.adj[p])
                        or len(set(directions)) != len(directions)
                        or not set(item["keepout_nodes"]) <= self.xyz.keys()):
                    raise ValueError(f"Invalid connection grid reserve for {uid}")
                if any(tuple(edge) not in self.links for edge in item["keepout_edges"]):
                    raise ValueError(f"Invalid connection edge reserve for {uid}")
                lo, hi = point(item["box_min_m"]), point(item["box_max_m"])
                if any(not l < x < h or abs((l + h) / 2 - x) > TOL
                       for l, x, h in zip(lo, self.xyz[p], hi, strict=True)):
                    raise ValueError(f"Connection reserve must be centred at {uid}")

    def axis(self, a, b):
        return 0 if abs(self.xyz[a][0] - self.xyz[b][0]) > TOL else 1

    def step(self, a, b):
        axis = self.axis(a, b)
        return axis, 1 if self.xyz[b][axis] > self.xyz[a][axis] else -1

    def crossings(self, path):
        """Locate wall intervals along the actual direction of a straight run."""
        offset = 0.0
        rows = []
        for a, b in zip(path, path[1:]):
            edge = self.links[a, b]
            length = edge["length_m"]
            if edge["penetrations"]:
                lo, hi = edge["wall_span_m"]
                if edge["a"] == b:
                    lo, hi = length - hi, length - lo
                rows.append(dict(walls=edge["penetrations"], opening=edge["penetration_opening"],
                                 width_m=edge["clear_width_m"], entry_m=offset + lo, exit_m=offset + hi))
            offset += length
        return rows
