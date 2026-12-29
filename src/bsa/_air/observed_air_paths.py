"""Supply-air topology over portable observations, with explicitly scoped equipment."""

from collections import defaultdict

from .air_checks import finding
from .port_paths.index import PortRoutes
from .readback.run_geometry import inspect_run
from .readback.topology import Index, joint

SERVICE = "supply_air"
THROUGH = {"duct", "flex_duct"}
FITTINGS = {"elbow", "tee", "cross", "transition", "union", "tap", "wye", "multiport", "cap"}


class AirPaths:
    def __init__(self, index: Index, passages):
        self.index = index
        self.adj = defaultdict(set)
        self.holds = {}
        self.faults = {}
        self.links = {}
        declared = {}
        for item in passages:
            equipment = index.one(item["mark"])
            if not equipment or equipment.role not in ("equipment", "accessory"):
                raise ValueError("A passage needs a unique equipment or accessory mark")
            inlet, outlet = [(equipment.uid, item[side]) for side in ("inlet", "outlet")]
            if inlet == outlet or any(k in declared or k not in index.ports for k in (inlet, outlet)):
                raise ValueError("A passage requires two distinct unused observed interfaces")
            for key, side in ((inlet, "in"), (outlet, "out")):
                port = index.ports[key]
                if port.service != SERVICE or port.direction not in (side, "both"):
                    raise ValueError("Incompatible passage service or direction")
            declared[inlet] = outlet
            declared[outlet] = inlet

        for e in index.elements.values():
            keys = [(e.uid, p.id) for p in e.ports if p.service == SERVICE]
            through = e.role in THROUGH or (e.role == "fitting" and e.fitting in FITTINGS)
            for key in keys:
                self.adj[key]
                if through and len(keys) > 1:
                    self._join(key, (e.uid, ""))
                elif key in declared:
                    self._join(key, declared[key])
                elif len(keys) > 1:
                    self.holds[key] = "unconfirmed_internal_passage"
                if key in index.invalid:
                    self.faults[key] = index.invalid[key]
                elif key in index.unresolved:
                    self.holds[key] = index.unresolved[key]
                elif key not in index.neighbour:
                    self.faults[key] = "open_port"
                else:
                    peer = index.neighbour[key]
                    other = index.ports[peer]
                    if other.service is None:
                        self.holds[key] = "missing_peer_service"
                    elif other.service != SERVICE:
                        self.faults[key] = "incompatible_service"
                    else:
                        self._join(key, peer)
                        self.links[key] = peer
        self.adj = {key: sorted(peers) for key, peers in self.adj.items()}

    def _join(self, left, right):
        self.adj[left].add(right)
        self.adj[right].add(left)

    def downstream(self, start):
        # Only the network side of this named discharge is in scope.
        graph = self.adj
        internal = [p for p in graph[start] if p[0] == start[0]]
        if internal:
            graph = graph.copy()
            graph[start] = [p for p in graph[start] if p[0] != start[0]]
            for p in internal:
                graph[p] = [k for k in graph[p] if k != start]
        return graph, PortRoutes(graph, start)

    def check_component(self, graph, paths, start, marks, tolerances):
        rows = []
        observed = set(paths)
        faults = [dict(port=k, reason=self.faults[k]) for k in sorted(observed & self.faults.keys())]
        unresolved = [
            dict(port=k, reason=self.holds[k])
            for k in sorted(observed & self.holds.keys())
            if k != start or self.holds[k] != "unconfirmed_internal_passage"
        ]
        edges = sum(len(graph[k]) for k in paths) // 2
        if edges >= len(paths):
            unresolved.append(dict(reason="cycle_in_supply_component"))
        rows.append(
            finding(
                "connections",
                "fail" if faults else "pending" if unresolved else "pass",
                marks,
                invalid=faults,
                unresolved=unresolved,
            )
        )
        for key in sorted(observed & self.links.keys()):
            other = self.links[key]
            if key >= other or other not in paths:
                continue
            evidence = joint(self.index, key, other, **tolerances)
            result = "fail" if evidence["failures"] else "pending" if evidence["pending"] else "pass"
            rows.append(finding("joint", result, [key[0], other[0]], ports=[key, other], **evidence))
        for uid in sorted({key[0] for key in observed}):
            item = self.index.elements[uid]
            if item.role not in THROUGH:
                continue
            evidence = inspect_run(item, **tolerances)
            result = "fail" if evidence["failures"] else "pending" if evidence["pending"] else "pass"
            rows.append(finding("run_geometry", result, [uid], **evidence))
        return rows

    def trace(self, start, mark, paths):
        device = self.index.one(mark)
        components = [self.index.elements[start[0]].mark, mark]
        if not device or device.role != "terminal":
            return finding("physical_path", "fail", components, reason="missing_or_ambiguous_terminal"), None
        ends = [p for p in device.ports if p.service == SERVICE]
        if len(ends) != 1:
            return finding(
                "physical_path", "pending", components, reason="unresolved_terminal_port"
            ), device.flow_l_s
        port = ends[0]
        end = (device.uid, port.id)
        actual = device.flow_l_s if device.flow_l_s is not None else port.flow_l_s
        if end not in paths:
            uncertain = (
                any(
                    k in self.holds and (k != start or self.holds[k] != "unconfirmed_internal_passage")
                    for k in paths
                )
                or end in self.holds
            )
            return finding(
                "physical_path",
                "pending" if uncertain else "fail",
                components,
                reason="no_reciprocal_path",
                terminal=end,
            ), actual
        route = [k for k in paths[end] if k in self.index.ports]
        reversed_ports = []
        unresolved = []
        for i, k in enumerate(route):
            direction = self.index.ports[k].direction
            expected = "in" if i and route[i - 1][0] != k[0] else "out"
            if direction in (None, "both"):
                unresolved.append(k)
            elif direction != expected:
                reversed_ports.append(k)
        result = "fail" if reversed_ports else "pending" if unresolved else "pass"
        return finding(
            "physical_path",
            result,
            components,
            ports=route,
            reversed_ports=reversed_ports,
            unresolved_direction=unresolved,
        ), actual
