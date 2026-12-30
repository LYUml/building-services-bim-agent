"""Read actual local placements, axes and swept footprints in the project frame."""

from math import dist

from ...readback.model import point
from ...readback.primitives import body_spec
from ...readback.sections import dot, unit


def placement(item, scale):
    from ifcopenshell.util.placement import get_local_placement

    position = item.ObjectPlacement
    if position is None or scale is None:
        return None
    visited = set()
    while position:
        if not position.is_a("IfcLocalPlacement"):
            return None
        if position.id() in visited:
            raise ValueError("Cyclic IFC product placement")
        visited.add(position.id())
        position = position.PlacementRelTo
    return get_local_placement(item.ObjectPlacement)


def world(matrix, scale, coords=(0.0, 0.0, 0.0)):
    if matrix is None:
        return None
    if len(coords) == 2:
        coords = (*coords, 0.0)
    if len(coords) != 3:
        raise ValueError("Expected two or three IFC coordinates")
    return point([float(x) * scale for x in (matrix @ (*coords, 1.0))[:3]])


def vector(matrix, index):
    return unit(tuple(float(x) for x in matrix[:3, index])) if matrix is not None else None


def _item(product, name, *, strict=False):
    reps = getattr(product.Representation, "Representations", ())
    items = [x for rep in reps if rep.RepresentationIdentifier == name for x in rep.Items]
    if len(items) > 1 and strict:
        raise ValueError(f"Ambiguous {name} on {product.GlobalId}")
    return items[0] if len(items) == 1 else None


def _vertices(line):
    if line.is_a("IfcPolyline"):
        return [p.Coordinates for p in line.Points]
    if line.is_a("IfcIndexedPolyCurve") and not line.Segments:
        return line.Points.CoordList
    return None


def axis(item, matrix, scale, *, strict):
    shape = _item(item, "Axis", strict=strict)
    if not shape or matrix is None:
        return ()
    coords = _vertices(shape)
    if not coords:
        if strict:
            raise ValueError("Unsupported IFC axis geometry")
        return ()
    return tuple(world(matrix, scale, p) for p in coords)


def _apply(matrix, position):
    from ifcopenshell.util.placement import get_axis2placement

    return matrix @ get_axis2placement(position) if position else matrix


def _sweep(solid, matrix):
    matrix = _apply(matrix, solid.Position)
    direction = unit(solid.ExtrudedDirection.DirectionRatios)
    if dist(direction, (0, 0, 1)) > 1e-8:
        return None
    return _apply(matrix, getattr(solid.SweptArea, "Position", None))


def profile_rings(profile):
    if profile.is_a("IfcRectangleProfileDef"):
        x, y = profile.XDim / 2, profile.YDim / 2
        return [[(-x, -y), (x, -y), (x, y), (-x, y)]]
    if not profile.is_a("IfcArbitraryClosedProfileDef"):
        return []
    curves = (profile.OuterCurve, *getattr(profile, "InnerCurves", ()))
    loops = []
    for curve in curves:
        coords = _vertices(curve)
        if not coords or len(coords) < 4 or coords[0] != coords[-1]:
            return []
        loops.append(coords[:-1])
    return loops


def _faceted(item, native):
    from importlib.metadata import PackageNotFoundError, version

    import ifcopenshell.geom

    from ...ifc_space_surfaces import read_prism

    for package, pin in (("manifold3d", "3.5.4"), ("shapely", "2.2.0"), ("numpy", "2.5.4")):
        try:
            if version(package) == pin:
                continue
        except PackageNotFoundError:
            pass
        native["space_gap"] = f"Faceted room inspection requires {package}=={pin}"
        return (), None
    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    try:
        floor, bottom, top, volume, count = read_prism(
            settings, item, length_tolerance_m=1e-6, area_tolerance_m2=1e-5, allow_voids=True
        )
    except (ValueError, RuntimeError) as error:
        native["space_gap"] = str(error)
        return (), None
    native["faceted_prism"] = dict(
        volume_m3=volume, triangles=count, area_m2=floor.area, length_tolerance_m=1e-6, area_tolerance_m2=1e-5
    )
    return tuple(
        tuple((x, y, bottom) for x, y in list(ring.coords)[:-1])
        for ring in (floor.exterior, *floor.interiors)
    ), top - bottom


def room(item, matrix, scale, *, strict, native):
    solid = _item(item, "Body", strict=strict)
    if solid is None or matrix is None:
        return (), None
    if solid.is_a("IfcExtrudedAreaSolid"):
        position = _sweep(solid, matrix)
        rings = profile_rings(solid.SweptArea)
        if position is not None and dist(vector(position, 2), (0, 0, 1)) <= 1e-8 and rings:
            loops = tuple(tuple(world(position, scale, p) for p in ring) for ring in rings)
            return loops, solid.Depth * scale
    if strict:
        raise ValueError("Unsupported or changed IFC room extrusion")
    if solid.is_a() in ("IfcPolygonalFaceSet", "IfcTriangulatedFaceSet", "IfcFacetedBrep"):
        return _faceted(item, native)
    return (), None


def check_sweep(item, element, matrix, scale):
    """A changed body cannot hide behind intact port properties."""
    solid = _item(item, "Body", strict=True)
    spec = body_spec(element)
    if spec is None and solid is None:
        return False
    message = "IFC swept envelope conflicts with its axis or end sections: " + element.uid
    if spec is None or not solid or not solid.is_a("IfcExtrudedAreaSolid") or matrix is None:
        raise ValueError(message)
    position = _sweep(solid, matrix)
    if (
        position is None
        or dist(world(position, scale), spec.start) > 1e-7
        or dist(vector(position, 2), spec.axis) > 1e-7
        or abs(solid.Depth * scale - spec.length) > 1e-7
    ):
        raise ValueError(message)
    profile = solid.SweptArea
    if profile.is_a() == "IfcCircleProfileDef" and spec.shape == "round":
        actual = (profile.Radius * 2 * scale,)
    elif profile.is_a() == "IfcRectangleProfileDef" and spec.shape == "rectangular":
        if element.box and dist(vector(position, 0), spec.width) > 1e-7:
            raise ValueError(message)
        if abs(dot(vector(position, 0), spec.width)) < 0.999999:
            raise ValueError(message)
        actual = (profile.XDim * scale, profile.YDim * scale)
    else:
        raise ValueError(message)
    if dist(spec.size, actual) > 1e-7:
        raise ValueError(message)
    return True
