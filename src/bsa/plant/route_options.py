"""Bounded port of RouteOptions in RevitAirflowDesigner.py.

Copyright (c) 2017 RevitAirflowDesigner. MIT, see route_options.LICENSE.
See route_options.json for the pinned source, hashes and changes. Geometry
supplies admissible paths. The caller must size and check each candidate.
"""

from itertools import product
import math


class RouteOptions:
    def __init__(self, source, paths, demands):
        if not demands or demands.keys() != paths.keys() or source in paths:
            raise ValueError(
                "Expected a distinct source and a path family per terminal"
            )
        self.source = source
        self.targets = sorted(demands)
        self.demands = demands
        self.individual_paths = {}
        for target in self.targets:
            if not math.isfinite(demands[target]) or demands[target] <= 0:
                raise ValueError("Missing positive terminal duty")
            variants = sorted({tuple(p) for p in paths[target]})
            for path in variants:
                if (
                    not path
                    or path[0] != source
                    or path[-1] != target
                    or len(set(path)) != len(path)
                    or set(path[:-1]).intersection(demands)
                ):
                    raise ValueError("Invalid path to " + str(target))
            if not variants:
                raise ValueError("Unroutable terminal " + str(target))
            self.individual_paths[target] = variants

    def create_all_path_combinations(self, limit):
        # Keep the original per-target product, but stream the indices.
        path_combinations = []
        for target in self.targets:
            path_combinations.append(range(len(self.individual_paths[target])))
        if math.prod(map(len, path_combinations)) > limit:
            raise ValueError("Route combination budget exceeded")
        return product(*path_combinations)

    def create_graph_options(self, limit=1024):
        seen = set()
        for path_combination in self.create_all_path_combinations(limit):
            edges = set()
            flows = {}
            for target_number, target in enumerate(self.targets):
                my_path = self.individual_paths[target][path_combination[target_number]]
                terminal_demand = self.demands[target]
                # Accumulate on each shared edge towards the source. Preserve
                # distinct downstream duties at an asymmetric branch.
                for i in range(len(my_path) - 1):
                    edge = (my_path[i], my_path[i + 1])
                    edges.add(edge)
                    flows[edge] = flows.get(edge, 0.0) + terminal_demand
            # Each path starts at the source. In this connected union a
            # second incoming edge is exactly a cycle or a reconvergence.
            if len({child for _, child in edges}) != len(edges):
                continue
            signature = tuple(sorted(edges))
            if signature in seen:
                continue
            seen.add(signature)
            yield flows
