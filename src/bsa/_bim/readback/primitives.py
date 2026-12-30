"""Conservative geometry shared by file writers. Never synthesize manufacturer bodies."""

from dataclasses import dataclass, replace
from math import dist

from .model import Element, Point
from .sections import cross, delta, dot, unit


@dataclass(frozen=True, slots=True)
class Sweep:
    start: Point
    axis: Point
    width: Point
    length: float
    shape: str
    size: tuple[float, ...]

    @property
    def ends(self):
        end = tuple(v + self.length * w for v, w in zip(self.start, self.axis, strict=True))
        return self.start, end


def body_spec(element: Element):
    """A proved run or an explicitly declared coordination volume."""
    box = element.box
    if box is None:
        run = straight(element)
        if element.outer_diameter_m is not None:
            if not run:
                raise ValueError("An outside envelope needs a measured straight run")
            return replace(run, size=(element.outer_diameter_m,))
        return run
    x, y, z = element.origin_m
    a, b, h = box.size_m
    return Sweep((x, y, z - h / 2), (0.0, 0.0, 1.0), box.x_axis, h, "rectangular", (a, b))


def transverse(axis):
    """Arbitrary local x is safe only for a round section or an unspecified frame."""
    i = min(range(3), key=lambda i: abs(axis[i]))
    return unit(cross(axis, tuple(float(j == i) for j in range(3))))


def _end(element, p):
    candidates = [port for port in element.ports if port.origin_m and dist(p, port.origin_m) <= 1e-5]
    return candidates[0] if len(candidates) == 1 else None


def straight(element: Element):
    """Require a straight run with matching, fully specified end sections."""
    if element.role not in ("duct", "pipe", "cable") or len(element.axis_m) != 2:
        return None
    start, end = element.axis_m
    length = dist(start, end)
    if length < 1e-6:
        return None
    tangent = unit(delta(end, start))
    a, b = _end(element, start), _end(element, end)
    if (
        not a
        or not b
        or a.shape not in ("round", "rectangular")
        or a.shape != b.shape
        or not a.size_m
        or not b.size_m
    ):
        return None
    if any(p.normal and sign * dot(unit(p.normal), tangent) < 0.999999 for p, sign in ((a, -1), (b, 1))):
        return None
    dims = b.size_m
    if a.shape == "rectangular":
        if (
            not a.width_axis
            or not b.width_axis
            or any(abs(dot(tangent, p.width_axis)) > 1e-6 for p in (a, b))
        ):
            return None
        width = unit(a.width_axis)
        alignment = abs(dot(width, unit(b.width_axis)))
        if alignment < 1e-6:
            dims = dims[::-1]
        elif alignment < 0.999999:
            return None
    else:
        width = transverse(tangent)
    if any(abs(x - y) > 1e-6 for x, y in zip(a.size_m, dims, strict=True)):
        return None
    return Sweep(start, tangent, width, length, a.shape, a.size_m)


def ensure_writable(model):
    from .topology import Index

    index = Index(model)
    if index.invalid or any(index.ports[key].peers for key in index.unresolved):
        raise ValueError(
            "Native conversion requires unambiguous, reciprocal in-scope port references. Inspect or export exchange JSON to retain the conflicts."
        )
    return index
