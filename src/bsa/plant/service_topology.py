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


def handler_paths(net):
    """Build ordered paths from outdoor hoods to each terminal on one air handler.

    Both pressure trees are rooted outside. On the return side the traversal
    therefore goes against the duct arrow. Recover the indoor legs from port
    ownership without using the hydraulic solver's list of runs.
    """
    nodes, ducts = net["nodes"], net["ducts"]
    handlers = [key for key, node in nodes.items() if node["kind"] == "AHU"]
    if len(handlers) != 1:
        raise ValueError("Expected one air handler in a shared network")
    unit = handlers[0]
    weather = {}
    covered_nodes = {unit}
    for name, run in ducts.items():
        a, b = run["a"], run["b"]
        if a == b or a not in nodes or b not in nodes:
            raise ValueError("Invalid shared duct endpoints at " + name)
        service = run["system"]
        if service not in {"OA", "EA"}:
            continue
        hood, handler, side = (a, b, "S") if service == "OA" else (b, a, "E")
        if (
            handler != unit
            or nodes[hood]["kind"] != "hood"
            or side in weather
            or hood in covered_nodes
        ):
            raise ValueError("Ambiguous shared weather connection at " + name)
        weather[side] = name
        covered_nodes.add(hood)
    if weather.keys() != {"S", "E"}:
        raise ValueError("Expected intake and discharge hoods for " + unit)

    paths = {}
    covered_ducts = set()
    for terminal, route in intended(nodes, ducts).items():
        side = ducts[route["branch"]]["system"]
        if side not in weather or route["equipment"] != unit:
            raise ValueError("Wrong shared air connection at " + terminal)
        chain = route["owners"]
        runs = [weather[side], *reversed(chain[1::2])]
        paths[terminal] = side, runs
        covered_nodes.update(chain[::2])
        covered_ducts.update(runs)
    if covered_nodes != nodes.keys() or covered_ducts != ducts.keys():
        raise ValueError("Unassigned nodes or ducts in shared air network " + unit)
    return paths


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


def confirmed_routes(graph):
    """Reject unresolved air and condensate traces both at first issue and replay."""
    if graph["faults"] or graph["pending"]:
        raise ValueError("Unresolved physical circuit. See physical-paths.json")

    drains = graph["condensate"]
    if (
        drains["faults"]
        or drains["pending"]
        or drains["untraced_ports"]
        or drains["warning_leads"]
        or drains["ambiguous_ports"]
    ):
        raise ValueError(
            "Incomplete condensate path, warning or grade. See physical-paths.json"
        )
    return drains["routes"]
