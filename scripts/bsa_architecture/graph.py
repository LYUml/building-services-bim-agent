"""Deterministic strongly connected components and short, actionable witnesses."""

from collections import defaultdict, deque


def collect(modules, imports, *, by="name", kinds=("top", "local")):
    def key(name):
        return getattr(modules[name], by)

    edges = defaultdict(list)
    for row in imports:
        if row.kind in kinds and row.origin == "internal":
            a, b = key(row.source), key(row.target)
            if a != b or by == "name":
                edges[a, b].append(row)
    return {pair: tuple(sorted(rows)) for pair, rows in sorted(edges.items())}


def adjacent(edges):
    graph = defaultdict(set)
    for a, b in edges:
        graph[a].add(b)
        graph.setdefault(b, set())
    return {a: sorted(v) for a, v in graph.items()}


def components(edges):
    """Iterative two-pass traversal so chain length does not depend on recursion limits."""
    graph = adjacent(edges)
    back = adjacent((b, a) for a, b in edges)
    seen = set()
    order = []
    for root in sorted(graph):
        stack = [(root, False)]
        while stack:
            v, done = stack.pop()
            if done:
                order.append(v)
            elif v not in seen:
                seen.add(v)
                stack.append((v, True))
                stack.extend((n, False) for n in graph[v] if n not in seen)
    groups = []
    while order:
        root = order.pop()
        if root not in seen:
            continue
        piece = []
        queue = [root]
        while queue:
            v = queue.pop()
            if v in seen:
                seen.remove(v)
                piece.append(v)
                queue.extend(back[v])
        if len(piece) > 1 or (root, root) in edges:
            groups.append(tuple(sorted(piece)))
    return sorted(groups, key=lambda g: (-len(g), g))


def cyclic(edges):
    assignment = {item: k for k, c in enumerate(components(edges)) for item in c}
    return {
        e: rows
        for e, rows in edges.items()
        if e[0] in assignment and assignment[e[0]] == assignment.get(e[1])
    }


def witness(graph, edge):
    """Breadth-first return path for the exact edge that tripped a check."""
    start, end = edge
    parent = {end: None}
    pending = deque([end])
    while pending:
        current = pending.popleft()
        if current == start:
            path = [start]
            while parent[path[-1]] is not None:
                path.append(parent[path[-1]])
            return [start, *reversed(path)]
        for n in graph.get(current, ()):
            if n not in parent:
                parent[n] = current
                pending.append(n)
    raise ValueError("No cycle through edge " + repr(edge))
