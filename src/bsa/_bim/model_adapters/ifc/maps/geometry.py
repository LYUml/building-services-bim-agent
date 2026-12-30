"""Check the annotation style and remeasure the display tessellation via IfcOpenShell."""

from math import dist, isclose, isfinite

from ....readback import result_grid, result_mesh
from .. import shapes


def _definition(item, context):
    reps = getattr(item.Representation, "Representations", ())
    if len(reps) != 1:
        raise ValueError("Expected one workplane representation")
    rep = reps[0]
    if (
        rep.ContextOfItems != context
        or rep.RepresentationIdentifier != "Annotation"
        or rep.RepresentationType != "GeometricSet"
        or len(rep.Items) != 1
    ):
        raise ValueError("Expected an IFC 3D workplane annotation")
    group = rep.Items[0]
    if group.is_a() != "IfcGeometricSet" or not group.Elements:
        raise ValueError("Missing workplane surfaces")
    for patch in group.Elements:
        if (
            patch.is_a() != "IfcCurveBoundedPlane"
            or patch.InnerBoundaries
            or patch.OuterBoundary.is_a() != "IfcPolyline"
            or patch.StyledByItem
        ):
            raise ValueError("Expected a single style on simple IFC result surfaces")
        points = [p.Coordinates for p in patch.OuterBoundary.Points]
        if len(points) < 4 or points[0] != points[-1] or any(len(p) != 2 for p in points):
            raise ValueError("Open or malformed workplane polygon")
    (styled,) = group.StyledByItem
    (style,) = styled.Styles
    if style.is_a() != "IfcSurfaceStyle" or style.Side != "BOTH":
        raise ValueError("Expected a two-sided result surface style")
    (shade,) = style.Styles
    if shade.is_a() != "IfcSurfaceStyleShading" or shade.Transparency != 0.0:
        raise ValueError("Expected an opaque workplane colour")
    rgb = shade.SurfaceColour
    return [rgb.Red, rgb.Green, rgb.Blue]


def _colour(components):
    rgb = []
    for v in components:
        if (
            not isfinite(v)
            or not 0 <= v <= 1
            or not isclose(v * 255, round(v * 255), abs_tol=1e-7, rel_tol=0)
        ):
            raise ValueError("Expected sRGB channel bytes on an IFC result")
        rgb.append(round(v * 255))
    return rgb


def measure(item, origin, context, settings):
    import ifcopenshell.geom

    pose = shapes.placement(item, 1.0)
    if pose is None or dist(shapes.world(pose, 1.0), origin) > result_grid.TOLERANCE:
        raise ValueError("IFC annotation origin differs from its workplane sensor")
    expected = _colour(_definition(item, context))
    # Keep the owner alive while reading the native geometry buffer.
    shape = ifcopenshell.geom.create_shape(settings, item)
    mesh = shape.geometry
    indices = mesh.faces
    vertices = mesh.verts
    if not indices or len(indices) % 3 or len(vertices) % 3 or len(mesh.material_ids) * 3 != len(indices):
        raise ValueError("Invalid IFC workplane tessellation")
    materials = mesh.materials
    for index in set(mesh.material_ids):
        if index < 0 or index >= len(materials):
            raise ValueError("Missing IFC surface style in the tessellation")
        material = materials[index]
        if material.transparency != 0.0 or _colour(material.diffuse.components) != expected:
            raise ValueError("Rendered colour differs from the IFC surface style")
    xyz = [vertices[i : i + 3] for i in range(0, len(vertices), 3)]
    triangles = [[xyz[k] for k in indices[i : i + 3]] for i in range(0, len(indices), 3)]
    return dict(loops_m=result_mesh.measured(triangles), rgb=expected), len(triangles)
