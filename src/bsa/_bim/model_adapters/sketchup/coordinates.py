"""Compose rigid group placements without changing metric dimensions."""

from dataclasses import dataclass
from math import dist, isfinite

from ...readback.sections import connector_axes, cross, dot
from .entities import IDENTITY, ZERO, placement


@dataclass(frozen=True)
class Pose:
    origin: tuple = ZERO
    basis: tuple = IDENTITY

    def vector(self, v):
        return tuple(dot(row, v) for row in zip(*self.basis, strict=True))

    def point(self, p):
        return tuple(x + y for x, y in zip(self.origin, self.vector(p), strict=True))

    def child(self, api, ref, kind="Group"):
        origin, axes = placement(api, ref, kind)
        if not all(isfinite(x) for x in origin):
            raise ValueError("Non-finite SketchUp group location")
        try:
            axes = connector_axes(axes)
        except ValueError as error:
            raise ValueError("Scaled or skewed SketchUp placement axes") from error
        if dist(cross(axes[0], axes[1]), axes[2]) > 2e-6:
            raise ValueError("Mirrored, scaled or skewed SketchUp placement")
        return Pose(self.point(origin), tuple(self.vector(v) for v in axes))


def local_axis(points, base):
    from ...readback.sections import delta

    return [delta(p, base) for p in points]
