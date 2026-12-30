"""Plan and height checks for upright allocations and horizontal round duct envelopes."""

from dataclasses import dataclass
from itertools import combinations

from shapely import LineString, Polygon

from .envelopes import corners
from .footprints import polygon
from .model import number
from .primitives import straight


@dataclass(frozen=True, slots=True)
class Extent:
    uid: str
    kind: str
    footprint: Polygon
    bottom: float
    top: float

    def overlap(self, other):
        return min(self.top, other.top) - max(self.bottom, other.bottom)


def building(part):
    """Keep virtual opening and stair reservations distinguishable from solid fabric."""
    z = part.loops_m[0][0][2]
    return Extent(part.uid, part.kind, polygon(part, z_tolerance_m=1e-6)[0], z, z + part.height_m)


def allocation(e, *, tolerance, outer_diameter_m=None):
    if e.box:
        h = e.box.size_m[2] / 2
        shape = Polygon([p[:2] for p in corners(e)])
        return Extent(e.uid, e.box.kind, shape, e.origin_m[2] - h, e.origin_m[2] + h)
    run = straight(e)
    if not run or run.shape != "round" or abs(run.ends[0][2] - run.ends[1][2]) > tolerance:
        raise ValueError("Expected a coordination box or horizontal round run: " + e.uid)
    # Use the project's explicit reservation where an airflow bore is not the outside diameter.
    diameter = run.size[0] if outer_diameter_m is None else number(outer_diameter_m, positive=True)
    if diameter + tolerance < run.size[0]:
        raise ValueError("Duct reservation smaller than its section: " + e.uid)
    r = diameter / 2
    trace = LineString([p[:2] for p in run.ends])
    if trace.length <= tolerance:
        raise ValueError("Degenerate horizontal run: " + e.uid)
    levels = [p[2] for p in run.ends]
    return Extent(e.uid, e.role, trace.buffer(r, cap_style="flat"), min(levels) - r, max(levels) + r)


def _conflict(a, b, epsilon):
    return (
        a.overlap(b) > epsilon
        and a.footprint.intersects(b.footprint)
        and not a.footprint.intersection(b.footprint).buffer(-epsilon / 2).is_empty
    )


class Scene:
    """Require an explicit supported extent for every service object under review."""

    def __init__(self, model, *, tolerance):
        number(tolerance, positive=True)
        self.tolerance = tolerance
        self.fabric = [building(p) for p in sorted(model.architecture, key=lambda p: p.uid)]
        self.allocations = {
            e.uid: allocation(e, tolerance=tolerance) for e in sorted(model.elements, key=lambda e: e.uid)
        }

    def interferences(self):
        return [
            (a.uid, b.uid)
            for a, b in combinations(self.allocations.values(), 2)
            if _conflict(a, b, self.tolerance)
        ]

    def check(self, room, members, *, free_m):
        """Report the nearest floor-plan gap at the installed height and every overlap."""
        number(free_m, positive=True)
        if not room.height_m:
            raise ValueError("Room height required: " + room.uid)
        footprint = polygon(room, z_tolerance_m=self.tolerance)[0]
        base = room.loops_m[0][0][2]
        items = [self.allocations[k] for k in sorted(members)]
        low = min(q.bottom for q in items) - base
        high = max(q.top for q in items) - base
        margin = min(q.footprint.distance(footprint.boundary) for q in items)
        limits = footprint.buffer(self.tolerance)
        failures = []
        if low < free_m - self.tolerance:
            failures.append("insufficient clear height")
        if high > room.height_m + self.tolerance:
            failures.append("above room ceiling")
        closest = None
        for q in items:
            if not limits.covers(q.footprint):
                failures.append(q.uid + " outside room boundary")
            for a in self.fabric:
                if a.overlap(q) <= self.tolerance:
                    continue
                gap = a.footprint.distance(q.footprint)
                if closest is None or gap < closest["gap_m"]:
                    closest = dict(member=q.uid, part=a.uid, kind=a.kind, gap_m=gap)
                if gap == 0 and _conflict(q, a, self.tolerance):
                    failures.append(f"{q.uid} overlaps {a.kind} {a.uid}")
        return dict(clear_m=low, top_m=high, room_edge_m=margin, nearest_fabric=closest, failures=failures)
