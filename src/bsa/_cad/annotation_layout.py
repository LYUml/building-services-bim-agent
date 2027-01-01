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

    def search(remaining, causes, depth):
        nonlocal budget
        if not remaining:
            return {}, 0
        key = min(remaining, key=lambda k: len(remaining[k]))
        # Each bit names an earlier placement that removed a pose. A failed
        # subtree can skip alternatives only when its proof excludes this depth.
        bit = 1 << depth
        conflict = causes.get(key, 0)
        for i in remaining[key]:
            if budget <= 0:
                raise ValueError("Drawing annotation search limit reached")
            budget -= 1
            if i not in blocked:
                blocked[i] = set(index.query(shapes[i], predicate="intersects"))
            rest = {}
            reasons = causes.copy()
            for k, ids in remaining.items():
                if k == key:
                    continue
                live = [j for j in ids if j not in blocked[i]]
                if len(live) != len(ids):
                    reasons[k] = causes.get(k, 0) | bit
                if not live:
                    failed = reasons[k]
                    break
                rest[k] = live
            else:
                solution, failed = search(rest, reasons, depth + 1)
                if solution is not None:
                    solution[key] = groups[key][choices[key].index(i)][0]
                    return solution, 0
            if not failed & bit:
                return None, failed
            conflict |= failed ^ bit
        return None, conflict

    if not prune:
        return search(choices, {}, 0)[0]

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
            return search(kept, {}, 0)[0]
        live = kept
