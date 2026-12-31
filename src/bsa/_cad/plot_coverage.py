"""Continuous coverage of a paper line by printed strokes, in millimetres."""

from collections import defaultdict
from math import dist, floor, hypot, sqrt


def _span(x, y, u, v, radius):
    """Intersect the horizontal axis with a segment enlarged by a circular tolerance.

    The intersection is convex. Its endpoints lie on the end circles or the
    two straight sides. Either circle alone may cover a very short edge.
    """
    contacts = []
    for a, b in ((x, y), (u, v)):
        if abs(b) <= radius:
            half = sqrt(radius * radius - b * b)
            contacts.extend((a - half, a + half))
    if v != y:
        dx, dy = u - x, v - y
        scale = radius / hypot(dx, dy)
        for sign in (-scale, scale):
            t = -(y + sign * dx) / dy
            if 0 <= t <= 1:
                contacts.append(x - sign * dy + t * dx)
    if contacts:
        return min(contacts), max(contacts)
    return None


def _bins(a, b, padding, limit):
    # Bound the index to the sheet even when an input line extends beyond it.
    lo = floor(max(0, min(a, b) - padding) / 5)
    hi = floor(min(limit, max(a, b) + padding) / 5)
    return range(lo, hi + 1)


class PrintedLines:
    """Index independent X/Y extents. A pen lift or a merged stroke can split an edge."""

    def __init__(self, size, segments):
        self.size = size
        self.lines = []
        self.axes = (defaultdict(set), defaultdict(set))
        for a, b in segments:
            if a == b:
                continue
            for axis, bins in enumerate(self.axes):
                for cell in _bins(a[axis], b[axis], 0, size[axis]):
                    bins[cell].add(len(self.lines))
            self.lines.append((a, b))

    def _near(self, a, b, radius):
        groups = []
        for axis, bins in enumerate(self.axes):
            cells = _bins(a[axis], b[axis], radius, self.size[axis])
            groups.append([bins[i] for i in cells if i in bins])
        # A long row of hatching shares nearly every X bin. Search the
        # smaller index and check the other coordinate directly.
        axis = min((0, 1), key=lambda i: sum(map(len, groups[i])))
        other = 1 - axis
        lo = min(a[other], b[other]) - radius
        hi = max(a[other], b[other]) + radius
        for index in set().union(*groups[axis]):
            c, d = self.lines[index]
            if max(c[other], d[other]) >= lo and min(c[other], d[other]) <= hi:
                yield c, d

    def covers(self, a, b, radius):
        """Require the entire edge, not just endpoints or a few sampled points."""
        length = dist(a, b)
        if not length:
            return True
        dx, dy = (b[0] - a[0]) / length, (b[1] - a[1]) / length

        def local(p):
            x, y = p[0] - a[0], p[1] - a[1]
            return x * dx + y * dy, y * dx - x * dy

        spans = []
        for c, d in self._near(a, b, radius):
            x, y = local(c)
            u, v = local(d)
            # A row of transverse hatch lines cannot stand in for an edge.
            # The stroke must advance at least as far along the edge as across it.
            if abs(u - x) < abs(v - y):
                continue
            interval = _span(x, y, u, v, radius)
            if interval is None or interval[1] < 0 or interval[0] > length:
                continue
            if interval[0] <= 0 and interval[1] >= length:
                return True
            spans.append(interval)
        through = 0.0
        for lo, hi in sorted(spans):
            if lo > through:
                return False
            through = max(through, hi)
            if through >= length:
                return True
        return False
