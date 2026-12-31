"""Compare measured A3 paths with model geometry before checking text clearance."""

from itertools import pairwise
from math import dist

from ..pdf_geometry import strokes

# Only the operators emitted by the A3 renderer. Clipping, hidden text, mixed
# text spacing and other unsupported paint operations must not pass silently.
OPERATORS = frozenset(b"q Q cm w j J RG rg m l c h n S BT ET Tf TL Tm Tj T*".split())
CURVE_TOLERANCE = 0.002  # mm on paper


def _edges(item, paper, scale):
    from ezdxf.math import Vec2, Vec3, cubic_bezier_from_arc

    kind = item["kind"]
    if kind == "line":
        yield paper(item["start"]), paper(item["end"])
    elif kind == "polyline":
        points = [paper(p) for p in item["points"]]
        if item["closed"] and points[0] != points[-1]:
            points.append(points[0])
        yield from pairwise(points)
    elif kind == "circle":
        centre = Vec3(paper(item["center"]))
        for arc in cubic_bezier_from_arc(center=centre, radius=item["radius"] / scale):
            yield tuple((p.x, p.y) for p in arc.control_points)
    elif kind == "dimension":
        a, b = Vec2(paper(item["p1"])), Vec2(paper(item["p2"]))
        axis = (b - a).normalize()
        normal = axis.orthogonal()
        offset = normal * (item["distance"] / scale)
        out = normal if item["distance"] > 0 else -normal
        tick = (axis + normal) * 0.95
        for end in (a, b):
            yield end + out * 0.8, end + offset + out * 1.5
            yield end + offset - tick, end + offset + tick
        yield a + offset - axis * 1.4, b + offset + axis * 1.4
    elif kind != "text":
        raise ValueError("Unsupported A3 entity " + kind)


def measure(page, spec):
    from ezdxf.math import Bezier4P, Vec3

    scale = spec["sheet"]["scale"]
    x, y = spec["sheet"]["window"][:2]

    def paper(p):
        return ((p[0] - x) / scale, (p[1] - y) / scale)

    printed = strokes(page, supported=OPERATORS)
    paths, radii, lines = [], [], []
    for item in spec["entities"]:
        weight = spec["layers"][item["layer"]]["lineweight"] / 100
        for edge in _edges(item, paper, scale):
            stroke = next(printed, None)
            if (stroke is None or len(stroke.points) != len(edge)
                    or any(dist(a, b) > 0.01 for a, b in zip(edge, stroke.points))):
                raise ValueError("Missing or displaced PDF linework on " + item["id"])
            if abs(stroke.width - weight) > 0.001:
                raise ValueError("Printed lineweight differs on " + item["id"])
            if len(edge) == 2:
                lines.append(stroke.points)
                paths.append(stroke.points)
                radii.append(stroke.width / 2)
            else:
                curve = Bezier4P([Vec3(p) for p in stroke.points])
                paths.append([(p.x, p.y) for p in curve.flattening(CURVE_TOLERANCE)])
                radii.append(stroke.width / 2 + CURVE_TOLERANCE)
    if next(printed, None) is not None:
        raise ValueError("Unexpected PDF linework")
    return lines, paths, radii
