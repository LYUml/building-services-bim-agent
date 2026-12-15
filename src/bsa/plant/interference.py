"""Locate proven overlaps inside the nominal profiles of straight HVAC runs."""

from dataclasses import dataclass
from math import dist, isfinite

from .segment import delta, dot, parameters, point


# Numerical guard for a witness strictly inside two finite solids.
EPS = 1e-6
SCOPE = (
    "Straight axes in metres. Nominal circles or circles inscribed in rectangles. "
    "A witness lies inside both finite profiles. No clearance conclusion for "
    "other pairs, corners, insulation, joints, accessories, plant or linked work."
)


@dataclass(frozen=True)
class Run:
    mark: str | None
    element: int | None
    kind: str
    start: tuple
    end: tuple
    radius: float

    @classmethod
    def make(cls, mark, element, kind, start, end, mm):
        if not all(
            len(p) == 3 and all(type(x) in (int, float) and isfinite(x) for x in p)
            for p in (start, end)
        ):
            raise ValueError("Bad HVAC axis")
        if type(mm) not in (int, float) or not isfinite(mm) or mm <= 0:
            raise ValueError("Bad HVAC section")
        if dist(start, end) <= 2 * EPS:
            raise ValueError("Collapsed HVAC axis")
        return cls(mark, element, kind, tuple(start), tuple(end), mm / 2000)

    def inset(self, p):
        axis = delta(self.end, self.start)
        t = dot(delta(p, self.start), axis) / dot(axis, axis)
        radial = self.radius - dist(point(self.start, self.end, t), p)
        axial = min(t, 1 - t) * dist(self.start, self.end)
        return min(radial, axial)

    def interval(self, i):
        a, b = self.start[i], self.end[i]
        return min(a, b) - self.radius, max(a, b) + self.radius

    def inner(self, margin):
        fraction = min(0.5, margin / dist(self.start, self.end))
        return point(self.start, self.end, fraction), point(
            self.end, self.start, fraction
        )


def witness(a, b):
    """A near miss between rounded end caps cannot prove a clash at a flat end."""
    total = a.radius + b.radius
    for margin in (0, 4 * EPS, max(a.radius, b.radius)):
        ends, other = a.inner(margin), b.inner(margin)
        u, v = parameters(*ends, *other)
        p, q = point(*ends, u), point(*other, v)
        if dist(p, q) >= total:
            return None
        # Check the candidate inside BOTH finite barrels. This also rejects
        # butt joints, tangency and spurious contacts from round end caps.
        centre = point(p, q, a.radius / total)
        inset = min(a.inset(centre), b.inset(centre))
        if inset > EPS:
            return dict(
                marks=[a.mark, b.mark],
                element_ids=[a.element, b.element],
                kinds=[a.kind, b.kind],
                centres_m=[p, q],
                witness_m=centre,
                inset_mm=inset * 1000,
            )
    return None


def examine(runs):
    """Sweep along the widest range of midpoints. Preserve distinct coincident runs."""
    if len(runs) < 2:
        return []

    def span(i):
        positions = [x.start[i] + x.end[i] for x in runs]
        return max(positions) - min(positions)

    main = max(range(3), key=span)
    active, hits = [], []
    for current in sorted(runs, key=lambda r: r.interval(main)[0]):
        lower = current.interval(main)[0]
        active = [item for item in active if item.interval(main)[1] > lower]
        for item in active:
            if all(
                item.interval(i)[0] < current.interval(i)[1]
                and current.interval(i)[0] < item.interval(i)[1]
                for i in range(3)
                if i != main
            ):
                hit = witness(item, current)
                if hit:
                    hits.append(hit)
        active.append(current)
    return hits


class SectionConflict(ValueError):
    """A known conflict where at least one implicated run must change."""

    def __init__(self, message, *marks):
        super().__init__(message)
        self.marks = marks


def planned(ducts, pipes):
    runs = [
        Run.make(k, None, kind, row["start"], row["end"], row[field])
        for table, kind, field in ((ducts, "Duct", "mm"), (pipes, "Pipe", "od_mm"))
        for k, row in table.items()
    ]
    hits = examine(runs)
    if hits:
        x = hits[0]
        raise SectionConflict(
            f"Straight service clash {x['marks']} at {x['witness_m']} m "
            f"({len(hits)} pairs). Replan before authoring.",
            *x["marks"],
        )


def native(elements):
    runs = []
    skipped = []
    for x in elements:
        kind = x["native_class"]
        if kind not in ("Duct", "Pipe", "FlexDuct", "FlexPipe"):
            continue
        try:
            pts = x.get("axis_m") or []
            if kind.startswith("Flex") or len(pts) != 2:
                raise ValueError("Not a single rigid straight")
            shapes = {p.get("shape") for p in x["connectors"]}
            if shapes == {"Round"}:
                size = x.get("diameter_mm")
            elif shapes == {"Rectangular"}:
                sides = (x.get("width_mm"), x.get("height_mm"))
                if not all(type(v) in (int, float) and isfinite(v) for v in sides):
                    raise ValueError("Missing rectangle dimensions")
                size = min(sides)
            else:
                raise ValueError("Unsupported or unverified profile")
            run = Run.make(x["mark"], x["id"], kind, *pts, size)
            length = x.get("length_m")
            if type(length) not in (int, float) or not abs(dist(*pts) - length) <= EPS:
                raise ValueError("Axis length mismatch")
            runs.append(run)
        except ValueError as e:
            skipped.append(dict(element_id=x["id"], mark=x["mark"], reason=str(e)))
    return dict(
        scope=SCOPE,
        frame="shared",
        checked=len(runs),
        skipped=skipped,
        overlaps=examine(runs),
    )
