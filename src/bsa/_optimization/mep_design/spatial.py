"""Coordinate full run and connection reservations in one verified routing frame."""

from dataclasses import dataclass
from math import isfinite, sqrt

from bsa.design_inputs import number
from bsa.service_routes.geometry import _boxes, asset

TOL = 1e-7
_BATCH = 400000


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
    number(gap, "inter-service gap", minimum=0)
    if not left or not right:
        raise ValueError("Each network needs at least one physical part")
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


def _pack(layouts):
    """Index exact physical extents. A mark can move and different marks can coincide."""
    import numpy as np

    indices, groups = {}, []
    for parts in layouts.values():
        ids = [indices.setdefault((tuple(b.lo), tuple(b.hi)), len(indices)) for b in parts]
        if not ids:
            raise ValueError("Each network needs at least one physical part")
        groups.append(ids)
    bounds = np.asarray(list(indices), dtype=np.float64)
    return groups, bounds[:, 0], bounds[:, 1]


def _overlaps(alo, ahi, blo, bhi, limit):
    """The gap on each axis bounds the 3-D separation from below."""
    import numpy as np

    step = max(1, _BATCH // len(blo))
    for start in range(0, len(alo), step):
        left = slice(start, start + step)
        for offset in range(0, len(blo), _BATCH):
            right = slice(offset, offset + _BATCH)
            near = alo[left, None, 2] - bhi[right, 2] < limit
            near &= blo[right, 2] - ahi[left, None, 2] < limit
            for axis in (0, 1):
                if not near.any():
                    break
                near &= alo[left, None, axis] - bhi[right, axis] < limit
                near &= blo[right, axis] - ahi[left, None, axis] < limit
            a, b = np.nonzero(near)
            if not len(a):
                continue
            a += start
            b += offset
            distances = np.maximum(alo[a] - bhi[b], blo[b] - ahi[a])
            failed = np.max(distances, axis=1) < -TOL
            if limit > 0:
                failed |= np.sqrt(np.sum(np.maximum(distances, 0) ** 2, axis=1)) < limit
            yield a[failed].tolist(), b[failed].tolist()


def conflicts(left, right, gap):
    """Compute each physical clash once, then propagate it to all owning layouts."""
    import numpy as np

    number(gap, "inter-service gap", minimum=0)
    if not left or not right:
        return np.zeros((len(left), len(right)), dtype=bool)
    if len(left) < len(right):
        return conflicts(right, left, gap).T
    ai, alo, ahi = _pack(left)
    bi, blo, bhi = _pack(right)
    # Each bit denotes one right-hand layout in its original order.
    owners = [0] * len(blo)
    for column, items in enumerate(bi):
        bit = 1 << column
        for item in items:
            owners[item] |= bit
    blocked = [0] * len(alo)
    for a, b in _overlaps(alo, ahi, blo, bhi, gap - TOL):
        for i, j in zip(a, b, strict=True):
            blocked[i] |= owners[j]
    width = (len(right) + 7) // 8
    packed = bytearray()
    for items in ai:
        mask = 0
        for item in items:
            mask |= blocked[item]
        packed.extend(mask.to_bytes(width, "little"))
    rows = np.frombuffer(packed, dtype=np.uint8).reshape(len(left), width)
    return np.unpackbits(rows, axis=1, count=len(right), bitorder="little").view(bool)
