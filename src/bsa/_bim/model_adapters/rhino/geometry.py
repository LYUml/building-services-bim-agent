"""Measure native extrusions independently of the port record used to author them."""

from math import dist

from ...readback.sections import cross, delta, dot, unit
from .attributes import coords, vertices

LIMIT = 1e-8


def plane(r, base, x, y):
    return r.Plane(r.Point3d(*base), r.Vector3d(*x), r.Vector3d(*y))


def curve(r, points, *, close=False):
    values = [r.Point3d(*p) for p in points]
    if close and points[-1] != points[0]:
        values.append(values[0])
    result = r.PolylineCurve(values)
    if not result.IsValid:
        raise ValueError("Unsupported degenerate Rhino polyline")
    return result


def _corners(spec, base):
    w, h = spec.size
    y = cross(spec.axis, spec.width)
    return [
        tuple(p + i * w * u / 2 + j * h * v / 2 for p, u, v in zip(base, spec.width, y, strict=True))
        for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))
    ]


def envelope(r, spec):
    frame = plane(r, spec.start, spec.width, cross(spec.axis, spec.width))
    if spec.shape == "round":
        circle = r.Circle(spec.size[0] / 2)
        circle.Plane = frame
        profile = r.ArcCurve.CreateFromCircle(circle)
    else:
        profile = curve(r, _corners(spec, spec.start), close=True)
    return r.Extrusion.CreateWithPlane(profile, frame, spec.length, True)


def validate_solid(r, body):
    if (
        not isinstance(body, r.Extrusion)
        or not body.IsValid
        or not body.IsSolid
        or body.CapCount != 2
        or body.IsMiteredAtStart
        or body.IsMiteredAtEnd
    ):
        raise ValueError("Expected a valid, closed, unmitered 3DM extrusion")


def check_envelope(r, body, spec, scale):
    validate_solid(r, body)
    if not spec or body.ProfileCount != 1:
        raise ValueError("Unexpected 3DM run envelope")
    vec = delta(coords(body.PathEnd, scale), coords(body.PathStart, scale))
    if abs(dot(unit(vec), spec.axis)) < 0.999999:
        raise ValueError("Rhino envelope and centreline are not parallel")
    for i in (0, 1):
        centre = tuple(x + i * d * spec.length for x, d in zip(spec.start, spec.axis, strict=True))
        face = body.Profile3d(0, float(i))
        if spec.shape == "round":
            c = face.TryGetCircle()
            if (
                not c
                or abs(c.Radius * scale - spec.size[0] / 2) > LIMIT
                or dist(coords(c.Center, scale), centre) > LIMIT
            ):
                raise ValueError("Rhino circular envelope differs from the recorded run")
        else:
            measured = vertices(face, scale, closed=True)
            expected = _corners(spec, centre)
            if len(measured) != 4 or not all(any(dist(p, q) <= LIMIT for p in measured) for q in expected):
                raise ValueError("Rhino rectangular envelope differs from the recorded run")
