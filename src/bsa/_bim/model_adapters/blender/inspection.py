"""Measure saved object transforms and inspect edited geometry without executing modifiers."""

from math import dist, isclose

from ...readback.primitives import body_spec
from ...readback.sections import cross, delta, dot, unit
from ...readback.sweep_mesh import faces, polygon

GRID = 1e-5


def world(obj, scale, position=None):
    coord = obj.matrix_world.translation if position is None else obj.matrix_world @ position
    return tuple(float(v) * scale for v in coord)


def vector(obj, column):
    return unit(tuple(obj.matrix_world.to_3x3().col[column]))


def validate_transform(obj):
    rotation = obj.matrix_world.to_3x3()
    if (
        not isclose(rotation.determinant(), 1.0, abs_tol=2e-6)
        or any(abs(c.length - 1.0) > 2e-6 for c in rotation.col)
        or any(abs(rotation.col[a].dot(rotation.col[b])) > 2e-6 for a, b in ((0, 1), (1, 2), (0, 2)))
    ):
        raise ValueError("Apply or remove scaling, mirroring and shear on measured objects: " + obj.name)
    if (
        obj.library
        or obj.constraints
        or obj.modifiers
        or obj.animation_data
        or obj.instance_type != "NONE"
        or (obj.data and (obj.data.animation_data or getattr(obj.data, "shape_keys", None)))
    ):
        raise ValueError("Use static local engineering geometry: " + obj.name)


def read_axis(obj, scale):
    if obj.type != "MESH":
        raise ValueError("A centreline must be a mesh polyline")
    mesh = obj.data
    pairs = {tuple(sorted(e.vertices)) for e in mesh.edges}
    if (
        len(mesh.vertices) < 2
        or mesh.polygons
        or pairs != {(i, i + 1) for i in range(len(mesh.vertices) - 1)}
    ):
        raise ValueError("Broken or branched Blender centreline: " + obj.name)
    return tuple(world(obj, scale, p.co) for p in mesh.vertices)


def check_envelope(obj, element, scale):
    spec = body_spec(element)
    if spec is None and obj is None:
        return False
    message = "Blender run mesh differs from the current centreline or port dimensions: " + element.uid
    if spec is None or not obj or obj.type != "MESH":
        raise ValueError(message)
    shape = polygon(spec.shape, spec.size)
    count = len(shape)
    if (
        len(obj.data.vertices) != count * 2
        or len(obj.data.edges) != 3 * count
        or [tuple(p.vertices) for p in obj.data.polygons] != faces(count)
    ):
        raise ValueError(message)
    height = unit(cross(spec.axis, spec.width))
    # In a round duct, a rigid rotation about the axis may change the phase
    # of the polygon. Verify each chord, radius and longitudinal edge instead.
    points = [world(obj, scale, v.co) for v in obj.data.vertices]
    ends = element.axis_m or spec.ends
    for i, pt in enumerate(points):
        offset = delta(pt, ends[i // count])
        if abs(dot(offset, spec.axis)) > GRID:
            raise ValueError(message)
        if spec.shape == "rectangular":
            if (
                abs(2 * abs(dot(offset, spec.width)) - spec.size[0]) > 2 * GRID
                or abs(2 * abs(dot(offset, height)) - spec.size[1]) > 2 * GRID
            ):
                raise ValueError(message)
        elif abs(dist(pt, ends[i // count]) - spec.size[0] / 2) > GRID:
            raise ValueError(message)
        if i < count:
            if dist(offset, delta(points[i + count], ends[1])) > 2 * GRID:
                raise ValueError(message)
            if abs(dist(pt, points[(i + 1) % count]) - dist(shape[i], shape[(i + 1) % count])) > 2 * GRID:
                raise ValueError(message)
    return True


def read_profile(obj, scale):
    from mathutils import Vector

    if obj.type == "EMPTY":
        return (), obj.get("bsa_height_m")
    if obj.type != "CURVE" or dist(vector(obj, 2), (0, 0, 1)) > 1e-6:
        raise ValueError("A room needs a horizontal Blender curve")
    curve = obj.data
    if (
        curve.dimensions != "2D"
        or curve.bevel_depth
        or curve.offset
        or curve.fill_mode != "BOTH"
        or not curve.splines
    ):
        raise ValueError("Unsupported Blender space profile")
    loops = []
    for line in curve.splines:
        if line.type != "POLY" or not line.use_cyclic_u:
            raise ValueError("A room needs a closed linear profile")
        loops.append(
            tuple(world(obj, scale, Vector((p.co[0], p.co[1], -curve.extrude))) for p in line.points)
        )
    return tuple(loops), 2 * curve.extrude * scale or None
