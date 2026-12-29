"""Adapted from NetworkX 3.7 connected.py, BSD-3-Clause. See LICENSE.
BSA modification: accept an undirected adjacency mapping directly.
"""


def connected_components(G):
    seen = set()
    n = len(G)  # must be outside the loop to avoid performance hit with graph views
    for v in G:
        if v not in seen:
            c = _plain_bfs(G, n - len(seen), v)
            seen.update(c)
            yield c


def _plain_bfs(G, n, source):
    """A fast BFS node generator"""
    adj = G
    seen = {source}
    nextlevel = [source]
    while nextlevel:
        thislevel = nextlevel
        nextlevel = []
        for v in thislevel:
            for w in adj[v]:
                if w not in seen:
                    seen.add(w)
                    nextlevel.append(w)
            if len(seen) == n:
                return seen
    return seen
