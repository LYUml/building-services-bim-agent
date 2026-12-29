"""Mesh topology for supported straight run envelopes."""

from math import cos, sin, tau

from .primitives import straight
from .sections import cross, delta, unit

SIDES = 48


def polygon(shape, size):
    if shape == "round":
        r = size[0] * 0.5
        return [(r * cos(tau * i / SIDES), r * sin(tau * i / SIDES)) for i in range(SIDES)]
    x, y = (s * 0.5 for s in size)
    return [(-x, -y), (x, -y), (x, y), (-x, y)]


def faces(count):
    return [
        tuple(reversed(range(count))),
        tuple(range(count, 2 * count)),
        *((i, (i + 1) % count, (i + 1) % count + count, i + count) for i in range(count)),
    ]


def envelope(element, base, *, round_width=None):
    spec = straight(element)
    if spec is None:
        return None
    loop = polygon(spec.shape, spec.size)
    width = round_width if round_width and spec.shape == "round" else spec.width
    height = unit(cross(spec.axis, width))
    vertices = []
    for p in element.axis_m:
        local = delta(p, base)
        for x, y in loop:
            vertices.append(tuple(v + x * w + y * h for v, w, h in zip(local, width, height, strict=True)))
    return vertices, faces(len(loop))
