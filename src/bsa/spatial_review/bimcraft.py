"""BIMCraft crates/core/src/clash.rs. MIT, IPedrax and contributors. See upstream.json."""

from dataclasses import dataclass
import shapely as sh
import math

EPS = 1e-8  # 1e-5 mm in metres
MAX_SWEEP_PAIRS = 2_000_000


@dataclass
class Prism:
    key: str
    category: str
    profile: object
    low: float
    high: float
    mechanical: bool

    def __post_init__(self):
        if (
            not self.profile.is_valid
            or not self.profile.area > 0
            or not math.isfinite(self.low + self.high)
            or self.high <= self.low
        ):
            raise ValueError("Invalid prism " + self.key)
        a, b, c, d = self.profile.bounds
        self.lo = (a, b, self.low)
        self.hi = (c, d, self.high)


def overlap(left, right):
    lo = tuple(max(x, y) for x, y in zip(left.lo, right.lo))
    hi = tuple(min(x, y) for x, y in zip(left.hi, right.hi))
    if min(y - x for x, y in zip(lo, hi)) <= EPS:
        return
    return lo, hi


def inspect(shapes, limit=MAX_SWEEP_PAIRS):
    """AABB sweep followed by rotated footprint and height intersection."""
    if not shapes:
        return dict(candidates=0, hits=[])
    span = [
        max(o.hi[k] for o in shapes) - min(o.lo[k] for o in shapes) for k in range(3)
    ]
    axis = max(range(3), key=lambda i: (span[i], i))
    ordered = sorted(shapes, key=lambda o: (o.lo[axis], o.key))
    swept = candidates = 0
    largest = {}
    for i, left in enumerate(ordered):
        for j in range(i + 1, len(ordered)):
            right = ordered[j]
            if right.lo[axis] >= left.hi[axis] - EPS:
                break
            swept += 1
            if swept > limit:
                raise ValueError("Narrow the clash categories or split levels")
            if left.mechanical == right.mechanical:
                continue
            part, obstacle = (left, right) if left.mechanical else (right, left)
            cut = overlap(part, obstacle)
            if cut is None:
                continue
            candidates += 1
            if candidates > 100_000:
                raise ValueError("Too many candidate solids")
            lo, hi = cut
            for face in sh.get_parts(part.profile.intersection(obstacle.profile)):
                volume = face.area * (hi[2] - lo[2])
                if volume <= 1e-9:
                    continue
                p = face.representative_point()
                key = part.key, obstacle.key
                if key in largest and volume <= largest[key]["volume_m3"]:
                    continue
                largest[key] = dict(
                    ids=list(key),
                    systems=[part.category, obstacle.category],
                    at=[p.x, p.y, (lo[2] + hi[2]) / 2],
                    volume_m3=volume,
                    overlap_height_m=hi[2] - lo[2],
                )
    return dict(candidates=candidates, hits=[largest[k] for k in sorted(largest)])
