"""Independent checks on a small floor with a loop and two possible feeds."""

from collections import Counter
from copy import deepcopy
from itertools import combinations
from math import dist
from unittest import TestCase

from bsa.service_routes import generate
from bsa.service_routes.grid import Grid


def small_site():
    coords = dict(A=(0, 0), B=(1, 0), C=(2, 0), D=(3, 0), E=(1, 1), F=(2, 1),
                  G=(3, 1), H=(4, 1), I=(1, 2), J=(2, 2))
    xyz = {name: [*p, 2.4] for name, p in coords.items()}
    segments = ["AB", "BC", "CD", "BE", "EF", "FG", "GH", "CF", "EI", "FJ"]
    edges = [dict(a=a, b=b, length_m=dist(xyz[a], xyz[b]), penetrations=[]) for a, b in segments]
    edges[1].update(penetrations=["wall"], penetration_opening="door", wall_span_m=[0.2, 0.4],
                    clear_width_m=0.5)

    def port(uid, node, role, **data):
        return dict(id=uid, node=node, keepout_nodes=[], keepout_edges=[],
                    box_min_m=[v - 0.15 for v in xyz[node]], box_max_m=[v + 0.15 for v in xyz[node]],
                    **{role: [a if b == node else b for a, b in segments if node in (a, b)]}, **data)

    terminals = [port("T" + n, n, "last_nodes", room=r, flow_l_s=q)
                 for n, r, q in [("D", "East", 15), ("I", "West", 10), ("J", "North", 12)]]
    return dict(frame="test", nodes=[dict(id=k, xyz_m=p) for k, p in xyz.items()], edges=edges,
                sources=[port("U1", "A", "first_nodes"), port("U2", "H", "first_nodes")],
                terminals=terminals, rooms=[dict(id=t["room"], flow_l_s=t["flow_l_s"]) for t in terminals],
                max_outer_diameter_m=0.2, clearance_m=0.02, z_m=2.4)


def settings(**kw):
    params = dict(source="Synthetic path comparison", mode="all", paths_per_exit=None,
                  bend_penalty_m=0.7, opening_penalty_m=1, max_sources=2, min_sources=1,
                  max_rooms_per_source=3, layouts_per_assignment=None, min_straight_m=0.2)
    params.update(kw)
    return params


def reference(site):
    """Enumerate all subsets of undirected edges without using any path generator."""
    import networkx as nx

    allowed = [tuple(sorted((e["a"], e["b"]))) for e in site["edges"]]
    answers = set()
    for k in range(1, len(allowed) + 1):
        for links in combinations(allowed, k):
            g = nx.Graph()
            g.add_edges_from(links)
            if not set("DIJ") <= g.nodes or max(dict(g.degree()).values()) > 3:
                continue
            if any(n not in "ADHIJ" and degree == 1 for n, degree in g.degree()):
                continue
            if not nx.is_forest(g):
                continue
            if all(len(set("AH") & c) == 1 and set("DIJ") & c for c in nx.connected_components(g)):
                answers.add(tuple(sorted(links)))
    return answers


def signature(data, row):
    pairs = []
    for tid in row["trees"]:
        for run in data["trees"][tid]["runs"]:
            nodes = run["via"]
            pairs.extend(tuple(sorted(e)) for e in zip(nodes, nodes[1:]))
    return tuple(sorted(pairs))


class RouteTests(TestCase):
    def test_all_graph_forests(self):
        example = small_site()
        actual = generate(example, settings())
        expected = reference(example)
        self.assertTrue(actual["exhaustive_on_grid"])
        self.assertGreater(len(expected), 5)
        self.assertEqual(len(actual["layouts"]), len(expected))
        self.assertEqual({signature(actual, r) for r in actual["layouts"].values()}, expected)
        counts = Counter()
        for layout in actual["layouts"].values():
            q = layout["quantities"]
            counts[q["sources"]] += 1
            self.assertEqual(q["tees"], 3 - q["sources"])
            self.assertEqual(sum(actual["trees"][t]["flow_l_s"] for t in layout["trees"]), 37)
            allowances = (q["sources"] + 3) * 0.15 + q["elbows"] * 0.2 + q["tees"] * 0.3
            self.assertAlmostEqual(q["axis_length_m"] - q["straight_length_m"], allowances)
        self.assertEqual(set(counts), {1, 2})

    def test_backwards_crossing_and_clear_span(self):
        site = small_site()
        grid = Grid(site)
        opening = grid.crossings(["D", "C", "B"])[0]
        self.assertAlmostEqual(opening["entry_m"], 1.6)
        self.assertAlmostEqual(opening["exit_m"], 1.8)
        site["edges"][1]["clear_width_m"] = 0.235
        data = generate(site, settings())
        self.assertGreater(data["family_exclusions"]["insufficient_crossing_width"], 0)
        self.assertTrue(data["layouts"])
        self.assertFalse(any(r["quantities"]["penetrations"] for r in data["layouts"].values()))

    def test_intertree_reservations_and_hard_limits(self):
        site = small_site()
        site["sources"][1]["keepout_edges"] = [["C", "D"]]
        data = generate(site, settings(min_sources=2))
        self.assertFalse(data["layouts"])
        self.assertTrue(any("blocked_edge" in x["excluded"] for x in data["allocations"]))
        self.assertFalse(generate(small_site(), settings(max_rooms_per_source=1))["layouts"])
        site = small_site()
        site["terminals"][0]["keepout_nodes"] = ["C"]
        self.assertFalse(generate(site, settings())["layouts"])

    def test_bounded_keeps_connected_routes_only(self):
        site = small_site()
        config = settings(mode="shortlist", paths_per_exit=2, layouts_per_assignment=2)
        data = generate(site, config)
        self.assertFalse(data["exhaustive_on_grid"])
        self.assertTrue(data["layouts"])
        self.assertTrue(all(len(row["retained"]) <= 2 for row in data["allocations"]))
        self.assertLessEqual({signature(data, r) for r in data["layouts"].values()}, reference(site))
        site["nodes"].reverse()
        site["terminals"].reverse()
        site["edges"].reverse()
        self.assertEqual(generate(site, config), data)

    def test_invalid_inputs_fail_before_search(self):
        original = small_site()
        for section, key, value in (("edges", "length_m", 2), ("terminals", "flow_l_s", 0),
                                    ("sources", "first_nodes", ["X"]), ("nodes", "xyz_m", [2, 2, 9])):
            site = deepcopy(original)
            site[section][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                generate(site, settings())
        with self.assertRaises(ValueError):
            generate(original, settings(paths_per_exit=2))
