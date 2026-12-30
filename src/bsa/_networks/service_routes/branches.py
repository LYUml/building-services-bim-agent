"""Trace the served rooms of each straight and select declared service sizes."""

from math import fsum, isclose
from re import fullmatch

from bsa.optimization.policy import keys, number, table


def options(values, label):
    for name in table(values, label):
        if not fullmatch("[A-Za-z][A-Za-z0-9_-]{0,47}", name):
            raise ValueError("Invalid option ID for " + label)
    return values


def schedule(bands, sections, key, total):
    if not isinstance(bands, list) or not bands:
        raise ValueError("Provide a nonempty service sizing schedule")
    previous = 0
    for row in bands:
        keys(row, (key, "section"), "section band")
        upper = number(row[key], key, positive=True)
        if upper <= previous or row["section"] not in sections:
            raise ValueError("Use increasing positive duty limits with known sections")
        previous = upper
    if previous + 1e-9 < total:
        raise ValueError("Section schedule does not cover total connected duty")


def sections(tree, bands, key, limit):
    return [next(b["section"] for b in bands if b[limit] + 1e-9 >= run[key]) for run in tree["runs"]]


def loss_reference(grid, tree, run):
    origin = run["a"]
    kind = tree["nodes"][origin]["kind"]
    if kind == "source":
        return "entry_k"
    if kind == "elbow":
        return "elbow_k"
    if kind != "tee":
        raise ValueError("Unexpected run origin")
    incoming = next(r for r in tree["runs"] if r["b"] == origin)
    through = grid.axis(incoming["a"], origin) == grid.axis(origin, run["b"])
    return "tee_through_k" if through else "tee_turn_k"


def downstream(grid, tree):
    """Recover every path from run incidence, without using the recorded through-duty."""
    ends = {item["connection"]["room"]: node for node, item in tree["nodes"].items()
            if item["kind"] == "terminal"}
    source = grid.sources[tree["source"]]["node"]
    incoming = {run["b"]: i for i, run in enumerate(tree["runs"])}
    if (ends.keys() != tree["outlets"].keys() or len(incoming) != len(tree["runs"])
            or source in incoming or set(incoming) | {source} != set(tree["nodes"])):
        raise ValueError("Invalid branch network incidence")
    paths = {}
    loads = [[] for _ in tree["runs"]]
    for room, node in sorted(ends.items()):
        path = []
        while node != source:
            if node not in incoming or incoming[node] in path:
                raise ValueError("Disconnected service point or cyclic branch")
            i = incoming[node]
            loads[i].append(room)
            path.append(i)
            node = tree["runs"][i]["a"]
        paths[room] = path[::-1]
    for run, rooms in zip(tree["runs"], loads, strict=True):
        if not rooms or not isclose(fsum(grid.demand[k] for k in rooms), run[grid.duty_key],
                                     abs_tol=1e-9, rel_tol=1e-10):
            raise ValueError("Service path and downstream duty disagree")
    return paths, loads
