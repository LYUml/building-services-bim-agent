"""Undirected model owners for display and selection. No internal flow paths are inferred."""

from ..owner_components import connected_components
from .topology import Index


def groups(model, *, owners, services):
    """Group only reciprocal links of the requested service, including isolated owners."""
    index = Index(model)
    graph = {uid: set() for uid in sorted(owners)}
    for a, b in index.pairs():
        if a[0] not in graph or b[0] not in graph:
            continue
        service = index.ports[a].service
        if service in services and service == index.ports[b].service:
            graph[a[0]].add(b[0])
            graph[b[0]].add(a[0])
    return graph, list(connected_components(graph))
