"""Keep one predecessor per reachable port and reconstruct only requested paths."""

from collections.abc import Mapping

from . import _single_shortest_path


def _extend(prefix, step):
    # The NetworkX search calls join once per discovery, with a one-node step.
    # A linked prefix avoids copying a list for every intermediate vertex.
    return step[0], prefix


class PortRoutes(Mapping):
    """Read-only breadth-first paths. Ties follow the supplied neighbour order."""

    __slots__ = ("_tails",)

    def __init__(self, adjacency, start):
        self._tails = _single_shortest_path(
            adjacency, [start], {start: (start, None)}, len(adjacency), _extend
        )

    def __iter__(self):
        return iter(self._tails)

    def __len__(self):
        return len(self._tails)

    def __contains__(self, key):
        return key in self._tails

    def __getitem__(self, key):
        tail = self._tails[key]
        path = []
        while tail is not None:
            port, tail = tail
            path.append(port)
        path.reverse()
        return path
