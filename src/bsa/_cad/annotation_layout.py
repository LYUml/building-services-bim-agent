"""Choose non-overlapping placements from ordered sets of paper annotations."""

import shapely as sh


def choose(groups, *, budget=4096, prune=False):
    """Select one (value, geometry) per group and return its value, or None.

    Narrow groups are settled first. The order within a group specifies preference.
    """
    shapes = []
    choices = {}
    for key, group in groups.items():
        choices[key] = list(range(len(shapes), len(shapes) + len(group)))
        shapes.extend(box for _, box in group)
    index = sh.STRtree(shapes)
    blocked = {}

    def search(remaining):
        nonlocal budget
        if not remaining:
            return {}
        key = min(remaining, key=lambda k: len(remaining[k]))
        for i in remaining[key]:
            if budget <= 0:
                raise ValueError("Drawing annotation search limit reached")
            budget -= 1
            if i not in blocked:
                blocked[i] = set(index.query(shapes[i], predicate="intersects"))
            rest = {
                k: [j for j in ids if j not in blocked[i]]
                for k, ids in remaining.items()
                if k != key
            }
            if all(rest.values()):
                solution = search(rest)
                if solution is not None:
                    solution[key] = groups[key][choices[key].index(i)][0]
                    return solution
        return None

    if not prune:
        return search(choices)

    # Remove poses without support from every other group. Revisit
    # remaining poses if another group lost its last compatible option.
    live = choices
    while True:
        kept = {}
        for k, ids in live.items():
            valid = []
            for i in ids:
                if i not in blocked:
                    blocked[i] = set(index.query(shapes[i], predicate="intersects"))
                if all(
                    t == k or any(j not in blocked[i] for j in other)
                    for t, other in live.items()
                ):
                    valid.append(i)
            if not valid:
                return None
            kept[k] = valid
        if kept == live:
            return search(kept)
        live = kept
