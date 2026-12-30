"""Coordinate full run and connection reservations in one verified routing frame."""

from dataclasses import dataclass
from math import isfinite, sqrt

from bsa.service_routes.geometry import _boxes, asset

TOL = 1e-7


@dataclass(frozen=True)
class Box:
    mark: str
    lo: tuple
    hi: tuple

    def __post_init__(self):
        if len(self.lo) != 3 or len(self.hi) != 3 or not all(
            isfinite(a) and isfinite(b) and a < b for a, b in zip(self.lo, self.hi, strict=True)
        ):
            raise ValueError("Invalid coordination reserve for " + self.mark)


def network(grid, trees, prefix):
    for tree in trees:
        run = 0
        for bounds, nodes, straight in _boxes(grid, tree):
            z = grid.site["z_m"]
            low, high = z - grid.diameter / 2, z + grid.diameter / 2
            if straight:
                run += 1
                label = f'{tree["source"]}-D{run:03d}'
            else:
                node, = nodes
                part = tree["nodes"][node]
                label = asset(node, part)
                if "connection" in part:
                    box = part["connection"]
                    low, high = box["box_min_m"][2], box["box_max_m"][2]
            yield Box(prefix + label, (bounds[0][0], bounds[1][0], low),
                      (bounds[0][1], bounds[1][1], high))


def lighting(items, size):
    for fixture in items:
        bounds = [(a - s / 2, a + s / 2) for a, s in zip(fixture["centre_m"], size, strict=True)]
        lo, hi = zip(*bounds, strict=True)
        yield Box("L-" + fixture["id"], lo, hi)


def detail(left, right, gap):
    """Direct, independent check of all pair distances for an issued design."""
    closest = None
    conflicts = []
    for a in left:
        for b in right:
            xyz = [max(x - v, u - y) for x, y, u, v in zip(a.lo, a.hi, b.lo, b.hi, strict=True)]
            separation = sqrt(sum(max(0, v) ** 2 for v in xyz))
            closest = min(closest or (float("inf"), "", ""), (separation, a.mark, b.mark))
            if max(xyz) < -TOL or separation < gap - TOL:
                conflicts.append(dict(a=a.mark, b=b.mark, gap_m=separation))
    return dict(checks=len(left) * len(right), minimum_gap_m=closest[0], closest=list(closest[1:]),
                clearance_m=gap, failures=conflicts)


def conflicts(left, right, gap):
    """Batched broad phase, then true 3-D distances, with no XY-only exclusions."""
    import numpy as np

    def pack(table):
        boxes = [b for parts in table.values() for b in parts]
        indices = np.repeat(np.arange(len(table)), [len(parts) for parts in table.values()])
        return indices, np.array([b.lo for b in boxes]), np.array([b.hi for b in boxes])

    matrix = np.zeros((len(left), len(right)), dtype=bool)
    if not left or not right:
        return matrix
    ai, alo, ahi = pack(left)
    bi, blo, bhi = pack(right)
    if not len(ai) or not len(bi):
        raise ValueError("Each network needs at least one physical part")
    # Keep the temporary distance buffers bounded even for many room assignments.
    step = max(1, 400000 // len(bi))
    for start in range(0, len(ai), step):
        sl = slice(start, start + step)
        delta = np.maximum(alo[sl, None, 2] - bhi[:, 2], blo[:, 2] - ahi[sl, None, 2])
        if np.min(delta) >= gap - TOL:
            continue
        a, b = np.nonzero(delta < gap - TOL)
        a += start
        distances = np.maximum(alo[a] - bhi[b], blo[b] - ahi[a])
        failed = np.max(distances, axis=1) < -TOL
        if gap > TOL:
            failed |= np.sum(np.maximum(distances, 0) ** 2, axis=1) < (gap - TOL) ** 2
        matrix[ai[a[failed]], bi[b[failed]]] = True
    return matrix
