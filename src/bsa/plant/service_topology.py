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


def _adjacency(ducts):
    adjacency = defaultdict(list)
    for mark, d in ducts.items():
        for side, end in (("a", "b"), ("b", "a")):
            adjacency[d[side]].append((mark, d[end], side))
    return adjacency


def terminal_branches(plan):
    """Resolve each air terminal to its sole incident duct, independent of marks."""
    incident = _adjacency(plan["ducts"])
    branches = {}
    for mark, node in plan["nodes"].items():
        if node["kind"] == "terminal":
            if len(incident[mark]) != 1:
                raise ValueError("Missing or ambiguous design branch at " + mark)
            branches[mark] = incident[mark][0][0]
    return branches


def intended(nodes, ducts):
    """Walk the design in the direction of its equipment, independently of the RVT."""
    adjacency = _adjacency(ducts)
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


def members(source, unit, issued=None):
    """Identify local circuits, ducts and nodes, including any paired outdoor units."""
    circuits = {k: r for k, r in source["circuits"].items() if r["unit"] == unit}
    if len(circuits) != 2 or {c["system"] for c in circuits.values()} != {"S", "E"}:
        raise ValueError("Expected two independent room circuits at " + unit)
    if issued and "ventilation" in issued:
        for kind, systems in (("intake", {"OA", "S"}), ("extract", {"X", "EA"})):
            side = issued["ventilation"][kind]
            extra = {
                k: r for k, r in source["circuits"].items() if r["unit"] == side["unit"]
            }
            if (
                sorted(extra) != side["circuits"]
                or len(extra) != 2
                or {v["system"] for v in extra.values()} != systems
            ):
                raise ValueError("Changed outdoor service identity " + unit)
            circuits.update(extra)
    ducts = {k: r for c in circuits.values() for k, r in c["ducts"].items()}
    nodes = {n for d in ducts.values() for n in (d["a"], d["b"])}
    return set(circuits), set(ducts), nodes
