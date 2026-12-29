"""Differential tests against BSA's retained unweighted NetworkX helper."""

import random
import unittest

from bsa.port_paths import from_port
from bsa.port_paths.index import PortRoutes


class PortRouteTests(unittest.TestCase):
    def test_directed_cycles_ties_and_unreachable_nodes(self):
        rng = random.Random(710)
        for size in range(1, 34):
            nodes = [(i, i % 3) for i in range(size)]
            graph = {k: rng.sample(nodes, rng.randrange(min(7, size) + 1)) for k in nodes}
            for start in nodes:
                expected = from_port(graph, start)
                routes = PortRoutes(graph, start)
                self.assertEqual(list(routes), list(expected))
                self.assertEqual(dict(routes), expected)
                self.assertEqual(routes.keys() & set(nodes), expected.keys())
                self.assertNotIn(("missing", 0), routes)
                with self.assertRaises(KeyError):
                    routes[("missing", 0)]

    def test_long_trunk_never_recurses_or_shares_mutable_results(self):
        length = 20_000
        graph = {i: (i + 1,) for i in range(length)}
        graph[length] = ()
        routes = PortRoutes(graph, 0)
        self.assertEqual(len(routes), length + 1)
        routes[length].clear()
        self.assertEqual(routes[length], list(range(length + 1)))
        self.assertEqual(routes[0], [0])
