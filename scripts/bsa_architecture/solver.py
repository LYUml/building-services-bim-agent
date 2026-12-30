"""Closed, non-budgetable import boundary for the finite decision solver."""

from collections import defaultdict, deque

ROOTS = (
    "bsa.optimization.search",
    "bsa.optimization.policy",
    "bsa.optimization.regret",
    "bsa.optimization.tradeoffs",
    "bsa.design_inputs",
)
# Both initializers execute even for a direct import of a leaf.
SURFACE = frozenset((*ROOTS, "bsa", "bsa.optimization"))


def violations(result):
    """Check every hop, including local, type-only and computed import sites."""
    if not SURFACE.intersection(result.modules).difference({"bsa"}):
        return
    outgoing = defaultdict(list)
    for row in result.imports:
        if row.source in SURFACE:
            outgoing[row.source].append(row)

    visited = set()
    for root in ROOTS:
        if root not in result.modules:
            continue
        queue = deque([(root, (root,))])
        while queue:
            name, path = queue.popleft()
            if name in visited:
                continue
            visited.add(name)
            parent = name.rpartition(".")[0]
            if parent in result.modules:
                queue.append((parent, (*path, parent)))
            for row in outgoing[name]:
                if row.origin == "stdlib":
                    continue
                route = (*path, row.target)
                if row.origin == "internal" and row.target in SURFACE:
                    queue.append((row.target, route))
                else:
                    yield (
                        f"{row.location(result.modules)} [{row.kind}] solver boundary "
                        + " -> ".join(route)
                        + f" ({row.origin})"
                    )
