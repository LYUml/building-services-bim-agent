"""Partition a measured supply by port-connected trees, independently of the host."""

from .primitives import ensure_writable


def trees(supply):
    index = ensure_writable(supply)
    if len(index.neighbour) != len(index.ports):
        raise ValueError("Unconnected supply port")
    systems = {}
    for e in supply.elements:
        if not e.ports or not e.ports[0].system or e.uid != e.mark:
            raise ValueError("Every supply object needs a unique mark and system")
        net = e.ports[0].system
        if any(p.system != net or p.service != "supply_air" for p in e.ports):
            raise ValueError("Mixed supply systems at " + e.uid)
        systems.setdefault(net, set()).add(e.uid)
    for key, members in systems.items():
        if key not in members or index.elements[key].role != "equipment":
            raise ValueError("Unidentified source " + key)
        seen = set()
        stack = [key]
        joints = 0
        while stack:
            uid = stack.pop()
            if uid in seen:
                continue
            seen.add(uid)
            for p in index.elements[uid].ports:
                joints += 1
                stack.append(index.neighbour[uid, p.id][0])
        if members != seen or joints != 2 * (len(members) - 1):
            raise ValueError("Expected one connected supply tree per feed " + key)
    return systems
