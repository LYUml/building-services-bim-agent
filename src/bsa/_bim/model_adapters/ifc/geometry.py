"""Native IFC placements, engineering axes and supported swept geometry."""

from ...readback.primitives import body_spec, transverse
from ...readback.sections import delta, unit

Z = (0.0, 0.0, 1.0)
X = (1.0, 0.0, 0.0)
ORIGIN = (0.0, 0.0, 0.0)


class Geometry:
    def __init__(self, model):
        self.model = model
        self.context = model.createIfcGeometricRepresentationContext(
            None, "Model", 3, 1e-7, self.frame(ORIGIN), None
        )

    def point(self, v):
        return self.model.createIfcCartesianPoint(tuple(map(float, v)))

    def direction(self, v):
        return self.model.createIfcDirection(tuple(map(float, v)))

    def frame(self, point, z=Z, x=X):
        return self.model.createIfcAxis2Placement3D(self.point(point), self.direction(z), self.direction(x))

    def placement(self, point=ORIGIN, *, parent=None, normal=None, width=None):
        z = unit(normal) if normal else transverse(width) if width else Z
        x = unit(width) if width else transverse(z) if normal else X
        return self.model.createIfcLocalPlacement(parent, self.frame(point, z, x))

    def representation(self, identifier, kind, item):
        return self.model.createIfcShapeRepresentation(self.context, identifier, kind, [item])

    def polyline(self, coords):
        return self.model.createIfcPolyline([self.point(p) for p in coords])

    def body(self, profile, position, depth):
        solid = self.model.createIfcExtrudedAreaSolid(profile, position, self.direction(Z), float(depth))
        return self.representation("Body", "SweptSolid", solid)

    def element(self, e, base):
        reps = []
        if e.axis_m:
            line = self.polyline(delta(p, base) for p in e.axis_m)
            reps.append(self.representation("Axis", "Curve3D", line))
        sweep = body_spec(e)
        if sweep:
            if sweep.shape == "round":
                profile = self.model.createIfcCircleProfileDef("AREA", None, None, float(sweep.size[0]) / 2)
            else:
                profile = self.model.createIfcRectangleProfileDef("AREA", None, None, *map(float, sweep.size))
            position = self.frame(delta(sweep.start, base), sweep.axis, sweep.width)
            reps.append(self.body(profile, position, sweep.length))
        return self.model.createIfcProductDefinitionShape(None, None, reps) if reps else None

    def space(self, s, base):
        if not s.loops_m:
            return None
        curves = []
        for ring in s.loops_m:
            if any(abs(p[2] - base[2]) > 1e-7 for p in ring):
                raise ValueError("IFC room profile requires horizontal rings at a common level")
            points = [delta(p, base)[:2] for p in ring]
            if points[-1] != points[0]:
                points.append(points[0])
            curves.append(self.polyline(points))
        if s.height_m is None:
            raise ValueError("IFC room extrusion requires a recorded height")
        if len(curves) == 1:
            profile = self.model.createIfcArbitraryClosedProfileDef("AREA", None, curves[0])
        else:
            profile = self.model.createIfcArbitraryProfileDefWithVoids("AREA", None, curves[0], curves[1:])
        body = self.body(profile, self.frame(ORIGIN), s.height_m)
        return self.model.createIfcProductDefinitionShape(None, None, [body])
