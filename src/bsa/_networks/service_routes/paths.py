"""Route alternatives by outlet and first leg, including distinct turning costs."""

from collections import defaultdict
from itertools import islice

from bsa.design_inputs import identifier, keys, number


def check(settings):
    fields = {"source", "mode", "paths_per_exit", "bend_penalty_m", "opening_penalty_m",
              "min_sources", "max_sources", "max_rooms_per_source", "min_straight_m",
              "layouts_per_assignment"}
    if isinstance(settings, dict) and "layouts_per_source_count" in settings:
        fields.add("layouts_per_source_count")
        value = settings["layouts_per_source_count"]
        if settings.get("mode") != "shortlist" or type(value) is not int or not 1 <= value <= 10000:
            raise ValueError("A cap per source count needs shortlist mode and a positive integer up to 10000")
    keys(settings, fields, "route generation")
    identifier(settings["source"], "routing search basis")
    for k in ("min_sources", "max_sources", "max_rooms_per_source"):
        if type(settings[k]) is not int or not 1 <= settings[k] <= 64:
            raise ValueError(f"Expected 1..64 for {k}")
    if settings["min_sources"] > settings["max_sources"]:
        raise ValueError("Source count limits are reversed")
    for name in ("bend_penalty_m", "opening_penalty_m"):
        number(settings[name], name, minimum=0)
    number(settings["min_straight_m"], "minimum straight allowance", positive=True)
    if settings["mode"] not in ("all", "shortlist"):
        raise ValueError("Route mode must be all or shortlist")
    for k, limit in (("paths_per_exit", 16), ("layouts_per_assignment", 5000)):
        value = settings[k]
        if settings["mode"] == "all":
            if value is not None:
                raise ValueError("Exhaustive routing does not allow shortlisting")
        elif type(value) is not int or not 1 <= value <= limit:
            raise ValueError(f"Expected 1..{limit} for {k}")


def _all(grid, s, t, blocked):
    """Exhaust every permitted simple path or explicitly stop at the work guard."""
    first, last = set(s["first_nodes"]), set(t["last_nodes"])
    source, target = s["node"], t["node"]
    path, seen = [source], {source}
    stack = [iter(sorted(first))]
    steps = 0
    while stack:
        node = next(stack[-1], None)
        if node is None:
            stack.pop()
            seen.remove(path.pop())
            continue
        steps += 1
        if steps > 200000:
            raise ValueError("Exhaustive path guard exceeded. Reduce the grid or use shortlist")
        if node in seen or node in blocked:
            continue
        if node == target:
            if path[-1] in last:
                yield (*path, node)
        else:
            stack.append(iter(grid.adj[node]))
            path.append(node)
            seen.add(node)


def _ranked(grid, s, t, blocked, settings):
    """Use NetworkX Yen searches in a directed edge-state graph.

    A state (a,b) has just reached b from a. Keeping the incoming axis in
    the state makes a turn an additive edge cost. Repeated physical stations
    are forbidden even when visited with different incoming directions.
    """
    import networkx as nx

    source, target = s["node"], t["node"]
    last = set(t["last_nodes"])
    count = settings["paths_per_exit"]
    graph = nx.DiGraph()
    sink = (target,)
    graph.add_node(sink)
    for a in sorted(grid.adj):
        if a == target or a in blocked:
            continue
        for b in grid.adj[a]:
            if b == source or b in blocked:
                continue
            if b == target:
                if a in last:
                    graph.add_edge((a, b), sink, weight=0)
                continue
            axis = grid.axis(a, b)
            for c in grid.adj[b]:
                if c in (source, a) or c in blocked or c == target and b not in last:
                    continue
                edge = grid.links[b, c]
                score = (edge["length_m"] + settings["bend_penalty_m"] * (grid.axis(b, c) != axis)
                         + settings["opening_penalty_m"] * bool(edge["penetrations"]))
                graph.add_edge((a, b), (b, c), weight=round(score, 9))
    for first in sorted(s["first_nodes"]):
        start = source, first
        if start not in graph:
            continue
        found = 0
        try:
            stream = nx.shortest_simple_paths(graph, start, sink, weight="weight")
            for path in islice(stream, 8 * count):
                nodes = (source, *(b for a, b in path[:-1]))
                if len(set(nodes)) == len(nodes):
                    yield nodes
                    found += 1
                    if found == count:
                        break
        except nx.NetworkXNoPath:
            continue


def options(grid, settings):
    paths, counts = {}, []
    for uid, s in grid.sources.items():
        for tid, t in grid.terminals.items():
            source, target = s["node"], t["node"]
            blocked = (set(s["keepout_nodes"]) - {source}) | (set(t["keepout_nodes"]) - {target})
            family = defaultdict(list)
            if source != target and not {source, target} & blocked:
                trials = (_all(grid, s, t, blocked) if settings["mode"] == "all"
                          else _ranked(grid, s, t, blocked, settings))
                for path in trials:
                    family[path[1]].append(path)
            paths[uid, tid] = dict(family)
            counts.append(dict(source=uid, terminal=tid, by_first={k: len(v) for k, v in family.items()}))
    return paths, counts
