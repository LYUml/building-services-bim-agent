"""Generate rooted, non-overlapping service forests from a checked building grid."""

from collections import Counter, defaultdict
from itertools import product
from math import prod

from bsa.plant.route_options import RouteOptions
from . import geometry, paths
from .grid import Grid


def _score(q, settings):
    return (q["axis_length_m"] + q["elbows"] * settings["bend_penalty_m"]
            + q["penetrations"] * settings["opening_penalty_m"])


def topology(tree):
    """Eliminate bends. Retain the named leaves below each real split."""
    by_leaf = {k: [v["connection"]["room"]] for k, v in tree["nodes"].items() if v["kind"] == "terminal"}
    parents = {r["b"]: r["a"] for r in tree["runs"]}
    groups = defaultdict(list)
    for last, rooms in by_leaf.items():
        while last in parents:
            last = parents[last]
            if tree["nodes"][last]["kind"] == "tee":
                groups[last].extend(rooms)
    return dict(rooms=sorted(tree["outlets"]), splits=sorted(sorted(v) for v in groups.values()))


class Families:
    def __init__(self, grid, settings):
        self.grid = grid
        self.settings = settings
        self.pairs, self.counts = paths.options(grid, settings)
        self.trees = {}
        self.cache = {}
        self.exclusions = Counter()
        self.combinations = 0

    def _connect(self, source, outlets):
        grid = self.grid
        root = grid.sources[source]["node"]
        demand = {grid.terminals[t]["node"]: grid.terminals[t][grid.duty_key] for t in outlets}
        if len(demand) != len(outlets) or root in demand:
            self.exclusions["duplicate_connection"] += 1
            return
        targets = set(demand)
        families = {grid.terminals[t]["node"]: self.pairs[source, t] for t in outlets}
        first = set.intersection(*(set(family) for family in families.values()))
        if not first:
            self.exclusions["no_common_source_exit"] += 1
        for exit_node in sorted(first):
            permitted = {k: [p for p in family[exit_node] if not targets.intersection(p[:-1])]
                         for k, family in families.items()}
            if not all(permitted.values()):
                self.exclusions["intermediate_terminal"] += 1
                continue
            options = RouteOptions(root, permitted, demand)
            count = prod(map(len, permitted.values()))
            self.combinations += count
            if self.combinations > 2000000:
                raise ValueError("Path product exceeds routing guard. Narrow the routing domain")
            seen = 0
            for flows in options.create_graph_options(limit=2000000):
                seen += 1
                try:
                    yield geometry.tree(grid, source, outlets, flows, self.settings["min_straight_m"])
                except geometry.Excluded as exc:
                    self.exclusions[str(exc)] += 1
            self.exclusions["reconvergence_or_duplicate"] += count - seen

    def group(self, source, rooms):
        if (source, rooms) not in self.cache:
            keys = []
            for outlets in product(*(self.grid.outlets[r] for r in rooms)):
                for tree in self._connect(source, outlets):
                    k = f"T{len(self.trees) + 1:06d}"
                    self.trees[k] = tree
                    keys.append(k)
                    if len(self.trees) > 100000:
                        raise ValueError("Too many supply trees. Narrow the routing domain")
            self.cache[source, rooms] = keys
        return self.cache[source, rooms]


def _assignments(grid, settings):
    """Each required room is allocated to exactly one usable source."""
    rooms = sorted(grid.rooms)
    low, high = settings["min_sources"], settings["max_sources"]
    served = defaultdict(list)
    if len(rooms) > 64 or len(grid.sources) > 64:
        raise ValueError("Use at most 64 rooms and 64 source locations per group")
    high = min(high, len(grid.sources), len(rooms))
    if high < low or high * settings["max_rooms_per_source"] < len(rooms):
        return

    def visit(i):
        if i == len(rooms):
            yield {k: tuple(v) for k, v in sorted(served.items())}
            return
        for s in grid.sources:
            if s not in served and len(served) == high:
                continue
            if len(served) + (s not in served) + len(rooms) - i - 1 < low:
                continue
            if len(served[s]) >= settings["max_rooms_per_source"]:
                continue
            served[s].append(rooms[i])
            yield from visit(i + 1)
            served[s].pop()
            if not served[s]:
                del served[s]

    yield from visit(0)


def _choose(options, settings):
    """Bounded mode interleaves distinct branching patterns before taking more routes."""
    options.sort(key=lambda x: (_score(x["quantities"], settings), x["trees"]))
    cap = settings["layouts_per_assignment"]
    if cap is None or len(options) <= cap:
        return options
    counts = Counter()
    ranked = []
    for i, row in enumerate(options):
        key = tuple(tuple(tuple(s) for s in t["splits"]) for t in row["topology"])
        ranked.append((counts[key], i))
        counts[key] += 1
    return [options[i] for _, i in sorted(ranked)[:cap]]


def _by_feed_count(layouts, allocations, settings):
    """Keep different source allocations before second paths for any one of them."""
    groups = defaultdict(list)
    for row in allocations:
        for index, uid in enumerate(row["retained"]):
            option = layouts[uid]
            groups[len(option["trees"])].append((index, _score(option["quantities"], settings), uid))
    keep = {uid for ranked in groups.values()
            for _, _, uid in sorted(ranked)[:settings["layouts_per_source_count"]]}
    for row in allocations:
        row["before_source_count_limit"] = len(row["retained"])
        row["retained"] = [uid for uid in row["retained"] if uid in keep]
    return {uid: option for uid, option in layouts.items() if uid in keep}


def generate(site, settings):
    """Retain the layout-generation boundary separately from the subsequent design search."""
    paths.check(settings)
    grid = Grid(site)
    families = Families(grid, settings)
    layouts, allocations = {}, []
    tested = 0
    for allocation in _assignments(grid, settings):
        groups = [families.group(k, rooms) for k, rooms in allocation.items()]
        count = prod(map(len, groups))
        tested += count
        if tested > 2000000 or len(allocations) >= 100000:
            raise ValueError("Source allocation guard exceeded. Reduce the floor or bound route options")
        alternatives, excluded = [], Counter()
        for keys in product(*groups):
            trees = [families.trees[key] for key in keys]
            if len(trees) > 1:
                try:
                    geometry.clear(grid, trees)
                except geometry.Excluded as exc:
                    excluded[str(exc)] += 1
                    continue
            alternatives.append(dict(trees=list(keys), quantities=geometry.quantities(trees),
                                     topology=[topology(t) for t in trees]))
        chosen = _choose(alternatives, settings)
        ids = []
        for layout in chosen:
            k = f"L{len(layouts) + 1:05d}"
            layouts[k] = layout
            ids.append(k)
        if len(layouts) > 10000:
            raise ValueError("More than 10000 layouts. Narrow the catalogue or request a shortlist")
        allocations.append(dict(rooms={k: list(v) for k, v in allocation.items()},
                                combinations=count, excluded=dict(excluded), valid=len(alternatives),
                                retained=ids))
    if "layouts_per_source_count" in settings:
        layouts = _by_feed_count(layouts, allocations, settings)
    used = sorted({key for row in layouts.values() for key in row["trees"]})
    return dict(
        schema="bsa.service-routes/1", settings=settings,
        exhaustive_on_grid=settings["mode"] == "all", path_counts=families.counts,
        path_combinations=families.combinations, family_exclusions=dict(families.exclusions),
        valid_trees=len(families.trees), tested_forests=tested, allocations=allocations,
        trees={k: families.trees[k] for k in used}, layouts=layouts, design_accepted=False,
    )
