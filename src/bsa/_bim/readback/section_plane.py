"""True-length vertical section through a caller-selected line in model XY."""

from dataclasses import dataclass
from math import dist

from shapely import LineString, Polygon, get_parts

from .footprints import polygon
from .sections import delta, dot, unit


@dataclass(frozen=True, slots=True)
class Plane:
    origin: tuple
    direction: tuple

    @classmethod
    def through(cls, a, b):
        return cls(tuple(a[:2]), unit(delta(b[:2], a[:2])))

    def xy(self, station, offset=0):
        u, v = self.direction
        return (self.origin[0] + station * u - offset * v, self.origin[1] + station * v + offset * u)

    def project(self, p):
        d = delta(p[:2], self.origin)
        u, v = self.direction
        return (dot(self.direction, d), dot((-v, u), d))

    def rect(self, left, right, near, far):
        return Polygon([self.xy(x, y) for x, y in ((left, near), (right, near), (right, far), (left, far))])

    def spans(self, shape):
        """Return disjoint horizontal intervals. Never bridge a shaft or a recess."""
        x0, y0, x1, y1 = shape.bounds
        bound = 1 + max(dist(self.origin, (x, y)) for x in (x0, x1) for y in (y0, y1))
        trace = LineString((self.xy(-bound), self.xy(bound)))
        result = []
        for line in get_parts(trace.intersection(shape)):
            if line.geom_type != "LineString" or line.length < 1e-8:
                continue
            result.append(tuple(sorted(self.project(p)[0] for p in (line.coords[0], line.coords[-1]))))
        return sorted(result)

    def containing(self, shape, start, end):
        candidates = [(a, b) for a, b in self.spans(shape) if a <= min(start, end) and max(start, end) <= b]
        if len(candidates) != 1:
            raise ValueError("Section crosses an opening or leaves the room")
        return candidates[0]

    def section(self, parts, *, left, right, base, top):
        """Cut a single storey with measured wall fragments and separate reference extents."""
        if left >= right or base >= top:
            raise ValueError("Empty section range")
        rows = []
        for p in sorted(parts, key=lambda p: p.uid):
            z = p.loops_m[0][0][2]
            low, high = max(base, z), min(top, z + p.height_m)
            if high <= low:
                continue
            for a, b in self.spans(polygon(p, z_tolerance_m=1e-6)[0]):
                a, b = max(left, a), min(right, b)
                if b - a >= 1e-7:
                    rows.append(
                        dict(
                            uid=p.uid,
                            source=p.source_uid,
                            kind=p.kind,
                            reference=p.is_reference,
                            x_m=[a, b],
                            z_m=[low, high],
                        )
                    )
        return rows
