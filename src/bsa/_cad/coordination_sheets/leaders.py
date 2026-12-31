"""Two-column callout placement in paper millimetres."""

from itertools import pairwise

import shapely as sh

LEFT, RIGHT = 73, 271
RADIUS = 0.52
# Two text lines and a 12 mm high PDF link must fit between successive rows.
_ROWS = tuple(53 + i * 202 / 15 for i in range(16))
_GAP = RADIUS + 0.18  # Include the leader line weight.


def _options(shape, index, tree, count):
    """Try short and long shoulders from exposed parts of each edge."""
    anchors = [
        (x + (u - x) * t, y + (v - y) * t)
        for (x, y), (u, v) in pairwise(shape.exterior.coords)
        for t in (0.5, 0.25, 0.75)
    ]
    paths = []
    for a in anchors:
        for column, margin in ((LEFT, 80), (RIGHT, 264)):
            knee = (margin + 4 * a[0]) / 5
            for y in _ROWS:
                end = (column, y)
                # Straight leader, long label shoulder, or a short shoulder at the symbol.
                paths.append([a, a, (margin, y), end])
                paths.append([a, a, (knee, y), end])
                paths.append([a, (knee, a[1]), (margin, y), end])
    lines = sh.linestrings(paths)
    # Never let an edge marker point back through its own symbol.
    lines = lines[sh.disjoint(lines, shape.buffer(-0.0001))]
    ends = sh.get_coordinates(sh.get_point(lines, -1))
    cost = sh.length(lines) + abs(sh.get_y(sh.get_point(lines, 0)) - ends[:, 1]) / 2
    # Prefer a clear departure over a line that grazes the duct edge beyond the marker.
    cost += 50 * sh.dwithin(sh.line_interpolate_point(lines, 2), shape, RADIUS)
    for row, other in tree.query(lines, predicate="intersects").T:
        if other != index:
            # Crossing another labelled run costs twice as much as crossing context.
            cost[row] += 400 if other < count else 200
    return [(cost[i], tuple(ends[i]), lines[i]) for i in cost.argsort(kind="stable")]


def place(targets, obstacles):
    """Reserve one slot per label and reconsider early choices from both ends."""
    if len(targets) > 2 * len(_ROWS):
        raise ValueError("Too many air callouts on a single plan")
    tree = sh.STRtree([shape.buffer(_GAP) for shape in (*targets.values(), *obstacles)])
    plans = {key: _options(shape, i, tree, len(targets)) for i, (key, shape) in enumerate(targets.items())}
    order = sorted(targets, key=lambda key: (targets[key].centroid.y, key))
    leaders = {}
    for sweep in (order, reversed(order), order):
        for key in sweep:
            leaders.pop(key, None)
            occupied = {line.coords[-1] for line in leaders.values()}
            best = float("inf")
            chosen = None
            for cost, end, line in plans[key]:
                if cost >= best:
                    break
                if end in occupied:
                    continue
                score = cost + 1200 * sum(line.distance(other) < _GAP for other in leaders.values())
                if score < best:
                    best, chosen = score, line
            if chosen is None:
                raise ValueError("No exposed air callout edge on " + key)
            leaders[key] = sh.remove_repeated_points(chosen)
    return leaders
