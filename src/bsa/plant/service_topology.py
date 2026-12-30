"""Design service types and directed terminal paths independent of native authoring."""

from collections import defaultdict

AIR_TYPES = {
    "S": "SupplyAir",
    "E": "ReturnAir",
    "X": "ExhaustAir",
    "OA": "SupplyAir",
    "EA": "ExhaustAir",
}
PIPE_TYPES = {"L": "SS Liquid", "G": "SS Gas", "C": "SS Condensate"}


def intended(nodes, ducts):
    """Walk the design in the direction of its equipment, independently of the RVT."""
    adjacency = defaultdict(list)
    for mark, d in ducts.items():
        for side, end in (("a", "b"), ("b", "a")):
            adjacency[d[side]].append((mark, d[end], side))
    result = {}
    for tag, node in nodes.items():
        if node["kind"] != "terminal":
            continue
        if len(adjacency[tag]) != 1:
            raise ValueError("Expected one design branch on " + tag)
        name, owner, side = adjacency[tag][0]
        edge = ducts[name]
        service = edge["system"]
        if (service, side) not in (("S", "b"), ("E", "a"), ("X", "a")):
            raise ValueError("Conflicting terminal service at " + tag)
        visited = {tag}
        route = [tag, name, owner]
        while nodes[owner]["kind"] != "AHU":
            if owner in visited or nodes[owner]["kind"] not in ("joint", "heater"):
                raise ValueError("Unknown or repeated design passage at " + owner)
            visited.add(owner)
            upstream = [
                (k, m)
                for k, m, s in adjacency[owner]
                if s == side
                and ducts[k]["system"] == service
                and ducts[k].get("circuit") == edge.get("circuit")
            ]
            if len(upstream) != 1:
                raise ValueError("Ambiguous design path upstream of " + tag + " at " + owner)
            k, owner = upstream[0]
            route.extend([k, owner])
        result[tag] = dict(owners=route, equipment=owner, branch=name, target_m3h=edge["q"])
    return result
