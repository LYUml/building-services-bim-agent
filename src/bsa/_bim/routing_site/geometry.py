"""Measured vertical prisms and one reversible rigid plan transform."""

from dataclasses import dataclass, replace
from math import fsum

from bsa.readback.model import identifier, number
from shapely import Polygon, orient_polygons
from shapely.affinity import affine_transform

from bsa.field.spaces import frame


@dataclass(frozen=True)
class Part:
    id: str
    kind: str
    p: Polygon
    z: float
    h: float

    def __post_init__(self):
        identifier(self.id, "survey id")
        identifier(self.kind, "survey kind")
        number(self.z)
        number(self.h, positive=True)
        if (
            self.p.geom_type != "Polygon"
            or not self.p.is_valid
            or self.p.is_empty
            or self.p.has_z
            or self.p.has_m
        ):
            raise ValueError("Need one horizontal polygon per object " + self.id)

    def meets(self, z, dz):
        return self.z <= z + dz and self.z + self.h >= z - dz

    def contains(self, z, dz):
        return self.z <= z - dz and self.z + self.h >= z + dz

    def row(self):
        p = orient_polygons(self.p)
        rings = [[[x, y, self.z] for x, y in list(ring.coords)[:-1]] for ring in [p.exterior, *p.interiors]]
        return dict(id=self.id, kind=self.kind, loops_m=rings, height_m=self.h, area_m2=p.area)


@dataclass(frozen=True)
class Axes:
    x: float = 0.0
    y: float = 0.0
    u: float = 1.0
    v: float = 0.0

    @classmethod
    def select(cls, spaces, brief):
        if brief.layer["align"] == "model":
            return cls()
        base = min(
            (p for p in spaces if p.kind in brief.service["source_kinds"]),
            key=lambda part: (-part.p.area, part.id),
        )
        _, _, u, v = frame(base.p)
        if u < 0 or (u == 0 and v < 0):
            u, v = -u, -v
        return cls(base.p.centroid.x, base.p.centroid.y, u, v)

    def local(self, part):
        x, y, u, v = self.x, self.y, self.u, self.v
        p = affine_transform(part.p, [u, v, -v, u, -fsum([u * x, v * y]), fsum([v * x, -u * y])])
        return replace(part, p=p)

    def mapping(self):
        return dict(
            origin_m=[self.x, self.y, 0.0],
            x_axis=[self.u, self.v, 0.0],
            y_axis=[-self.v, self.u, 0.0],
            z_axis=[0.0, 0.0, 1.0],
        )
