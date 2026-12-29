"""Trace native physical supply ports and explicit through-equipment passages."""
from collections import defaultdict

from .air_checks import finding, finite
from .port_paths.index import PortRoutes


DUCTS = {"OST_DuctCurves", "OST_FlexDuctCurves"}
FITTINGS = {"Elbow", "Tee", "Cross", "Transition", "Union", "TapAdjustable", "TapPerpendicular",
            "Wye", "MultiPort", "Cap"}


def marked(elements):
    index = defaultdict(list)
    for element in elements:
        if element.get("mark"):
            index[element["mark"]].append(element)
    return index


class PhysicalNetwork:
    def __init__(self, elements, bindings):
        self.owners = {e["id"]:e for e in elements}
        if len(self.owners) != len(elements) or len({e["uid"] for e in elements}) != len(elements):
            raise ValueError("Duplicate native identity in the observation")
        self.marks = marked(elements)
        self.ports = {}
        self.unknown = {}
        self.inconsistent = {}
        self.adj = defaultdict(set)
        for element in elements:
            owner = element["id"]
            keys = []
            for port in element["ports"]:
                key = (owner, port["id"])
                if key in self.ports or port["id"] < 0:
                    raise ValueError("Duplicate or invalid native port identity")
                self.ports[key] = port
                if port.get("system_type") == "SupplyAir":
                    self.adj[key]
                    keys.append(key)
            if element["category"] in DUCTS or element.get("part_type") in FITTINGS:
                for key in keys:
                    self.join(key, (owner, -1))
            elif len(keys) > 1:
                for key in keys:
                    self.unknown[key] = "no_declared_internal_passage"
        for key, port in self.ports.items():
            if key not in self.adj:
                continue
            if bool(port["peers"]) != port["connected"]:
                self.inconsistent[key] = "physical_flag_peer_disagreement"
            for raw_peer in port["peers"]:
                peer = tuple(raw_peer)
                other = self.ports.get(peer)
                if other is None:
                    self.unknown[key] = "outside_observation"
                elif (peer not in self.adj or not port["connected"] or not other["connected"]
                      or list(key) not in other["peers"] or peer[0] == key[0]):
                    self.inconsistent[key] = "incompatible_or_one_sided_peer"
                else:
                    self.join(key, peer)
        for binding in bindings:
            for passage in binding["passages"]:
                unit = self.one(passage["mark"])
                if not unit or unit["category"] not in ("OST_MechanicalEquipment", "OST_DuctAccessory"):
                    continue
                inlet, outlet = [(unit["id"], passage[n]) for n in ("inlet", "outlet")]
                if (inlet != outlet and inlet in self.adj and outlet in self.adj
                        and self.ports[inlet]["direction"] in ("In", "Bidirectional")
                        and self.ports[outlet]["direction"] in ("Out", "Bidirectional")):
                    self.join(inlet, outlet)
                    for key in (inlet, outlet):
                        if self.unknown.get(key) == "no_declared_internal_passage":
                            del self.unknown[key]
        self.adj = {key:sorted(neighbours) for key, neighbours in self.adj.items()}

    def one(self, mark):
        rows = self.marks.get(mark, ())
        return rows[0] if len(rows) == 1 else None

    def join(self, first, second):
        self.adj[first].add(second)
        self.adj[second].add(first)

    def interface(self, spec):
        unit = self.one(spec["mark"])
        key = (unit["id"], spec["port"]) if unit else None
        return key if key in self.adj else None

    def port_ref(self, key):
        element = self.owners[key[0]]
        port = self.ports[key]
        return dict(element=element["id"], uid=element["uid"], mark=element.get("mark"), port=key[1],
                    xyz_mm=port["xyz_mm"], flow_l_s=port["flow_l_s"], size_mm=port["size_mm"],
                    shape=port.get("shape"), axis=port.get("axis"))

    def downstream(self, supply):
        start = self.interface(supply)
        if start is None:
            return {}, {}
        graph = self.adj.copy()
        # Other branches on the opposite side of the source are outside the work order.
        internal = supply["toward"] == "equipment"
        graph[start] = [p for p in self.adj[start] if (p[0] == start[0]) == internal]
        for peer in self.adj[start]:
            if peer not in graph[start]:
                graph[peer] = [p for p in graph[peer] if p != start]
        return graph, PortRoutes(graph, start)

    def trace(self, supply, terminal, graph, paths):
        device = self.one(terminal)
        marks = [supply["mark"], terminal]
        if not device or device["category"] != "OST_DuctTerminal":
            return finding("physical_path", "fail", marks, reason="missing_or_ambiguous_supply_terminal"), []
        ends = [(device["id"],p["id"]) for p in device["ports"] if p.get("system_type") == "SupplyAir"]
        if len(ends) != 1 or self.interface(supply) is None:
            return finding("physical_path", "pending", marks, reason="unresolved_source_or_terminal_port"), []
        end = ends[0]
        if end in paths:
            route = [key for key in paths[end] if key[1] >= 0]
            bad = [self.port_ref(k) for k in route if k in self.inconsistent]
            return finding("physical_path", "fail" if bad else "pass", marks,
                           ports=[self.port_ref(k) for k in route], inconsistent=bad), route
        terminal_side = PortRoutes(graph, end)
        observed = set(paths) | set(terminal_side)
        uncertain = [dict(**self.port_ref(k), reason=self.unknown[k]) for k in sorted(observed & self.unknown.keys())]
        def frontier(reached):
            return [self.port_ref(k) for k in sorted(reached) if k in self.ports and k != self.interface(supply)
                    and (not self.ports[k]["peers"] or k in self.inconsistent)]
        return finding("physical_path", "pending" if uncertain and not (observed & self.inconsistent.keys()) else "fail",
                       marks, reason="no_reciprocal_path", terminal_frontier=frontier(terminal_side),
                       supply_frontier=frontier(paths), unresolved=uncertain), []

    def component_metrics(self, reached):
        owners = {k[0] for k in reached}
        interiors = {owner for owner,port in reached if port == -1}
        ducts = [self.owners[k] for k in sorted(interiors) if self.owners[k]["category"] in DUCTS]
        missing = [e["id"] for e in ducts if not finite(e.get("native_length_mm")) or e["native_length_mm"] <= 0]
        untyped = [k for k in sorted(owners) if self.owners[k]["category"] == "OST_DuctFitting"
                   and not self.owners[k].get("part_type")]
        return dict(duct_ids=[e["id"] for e in ducts], missing_native_lengths=missing,
                    installed_duct_length_m=None if missing else sum(e["native_length_mm"] for e in ducts)/1000,
                    elbow_count=None if untyped else sum(self.owners[k].get("part_type") == "Elbow" for k in interiors),
                    untyped_fittings=untyped)
