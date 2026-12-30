"""One source inventory, with separate package and file graphs."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cached_property
from itertools import pairwise

from . import directions, graph, sources
from .imports import Imports

GRAPHS = {
    "load": ("name", ("top",)),
    "runtime": ("name", ("top", "local")),
    "package": ("group", ("top", "local")),
}


@dataclass
class Analysis:
    modules: dict
    imports: list

    @classmethod
    def read(cls, entries):
        modules = sources.catalog(entries)
        rows = [row for m in modules.values() for row in Imports(modules, m).collect()]
        return cls(modules, rows)

    @cached_property
    def graphs(self):
        return {
            k: graph.collect(self.modules, self.imports, by=by, kinds=kinds)
            for k, (by, kinds) in GRAPHS.items()
        }

    @cached_property
    def groups(self):
        return {k: graph.components(g) for k, g in self.graphs.items()}

    @cached_property
    def debt(self):
        result = defaultdict(list)
        for key, edges in self.graphs.items():
            for pair, rows in graph.cyclic(edges).items():
                result[key, *pair].extend(rows)
        dynamic = Counter()
        for kind, row in directions.violations(self.modules, self.imports):
            target = row.target
            if kind == "computed":
                dynamic[row.source, target] += 1
                target += f"#{dynamic[row.source, target]}"
            result[kind, row.source, target].append(row)
        return dict(sorted(result.items()))

    def summary(self):
        return dict(
            files=len(self.modules),
            imports=dict(sorted(Counter(i.origin for i in self.imports).items())),
            roles=dict(sorted(Counter(directions.role(src) for src in self.modules.values()).items())),
            internal=dict(sorted(Counter(i.kind for i in self.imports if i.origin == "internal").items())),
            graphs={
                key: dict(
                    edges=len(self.graphs[key]),
                    groups=len(g),
                    members=sum(map(len, g)),
                    largest=len(g[0]) if g else 0,
                )
                for key, g in self.groups.items()
            },
            guarded=dict(sorted(Counter(rule for rule, _, _ in self.debt).items())),
        )

    def describe(self, rule, source, target):
        if rule in self.graphs:
            edges = self.graphs[rule]
            path = graph.witness(graph.adjacent(edges), (source, target))
            label = f"{rule} cycle: " + " -> ".join(path)
            rows = [edges[p][0] for p in pairwise(path)]
        else:
            label = f"{rule}: {source} -> {target}"
            rows = self.debt[rule, source, target]
        return "\n".join(
            [label, *[f"  {i.location(self.modules)} [{i.kind}] {i.source} -> {i.target}" for i in rows]]
        )
