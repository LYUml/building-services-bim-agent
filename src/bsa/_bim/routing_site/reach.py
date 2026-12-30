"""Pairwise graph connectivity before any topology, pressure or cost choice."""

from collections import defaultdict


def _adjacency(edges, conditional):
    linked = defaultdict(set)
    for edge in edges:
        if conditional or not edge["penetrations"]:
            a, b = edge["a"], edge["b"]
            linked[a].add(b)
            linked[b].add(a)
    return linked


def _can_reach(neighbours, source, terminal, margin):
    a, b = source["node"], terminal["node"]
    blocked = set(source["keepout_nodes"] + terminal["keepout_nodes"])
    forbidden = {frozenset(e) for e in source["keepout_edges"] + terminal["keepout_edges"]}
    if a == b or a in blocked or b in blocked:
        return False
    if not any(
        source["box_max_m"][i] + margin < terminal["box_min_m"][i]
        or terminal["box_max_m"][i] + margin < source["box_min_m"][i]
        for i in range(3)
    ):
        return False
    visited = {a, *blocked}
    stack = [a]
    while stack:
        vertex = stack.pop()
        for other in neighbours[vertex] - visited:
            if vertex == a and other not in source["first_nodes"]:
                continue
            if forbidden and frozenset([vertex, other]) in forbidden:
                continue
            if other == b:
                if vertex in terminal["last_nodes"]:
                    return True
                continue
            visited.add(other)
            stack.append(other)
    return False


def assess(rooms, edges, sources, terminals, margin):
    def paths(conditional):
        linked = _adjacency(edges, conditional)
        return {
            feed["id"]: [t["id"] for t in terminals if _can_reach(linked, feed, t, margin)]
            for feed in sources
        }

    free = paths(False)
    all_paths = paths(True) if any(e["penetrations"] for e in edges) else free
    result = dict(
        without_new_penetrations=free,
        with_declared_options=all_paths,
        scope="One connection pair at a time. No simultaneous routing, fittings, pressure, comfort or cost decision.",
    )
    failures = []
    if not sources:
        failures.append("No available supply connection")
    for room in rooms:
        candidates = {t["id"] for t in terminals if t["room"] == room["id"]}
        if not candidates:
            failures.append("No terminal position in " + room["id"])
        elif not any(candidates.intersection(row) for row in all_paths.values()):
            failures.append("No path from any feed to " + room["id"])
    return result, failures
