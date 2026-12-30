"""Optional independent solid-distance audit of one BSA coordination IFC.

Use the native body placements, never the plan footprints. Air bores remain
round in IFC. The check constructs the square clearance prisms of the
coordination specification around those axes and unmodelled fittings.
"""

from importlib.metadata import version
from math import dist

from bsa.readback.air_envelopes import TOL


def _solids(native, level, mm):
    import ifcopenshell.geom as geom
    import numpy as np
    from ifcopenshell.util.placement import get_axis2placement, get_local_placement

    def solid(element):
        (body,) = [
            i
            for rep in element.Representation.Representations
            if rep.RepresentationIdentifier == "Body"
            for i in rep.Items
        ]
        if (
            not body.is_a("IfcExtrudedAreaSolid")
            or body.SweptArea.Position
            or body.ExtrudedDirection.DirectionRatios != (0.0, 0.0, 1.0)
        ):
            raise ValueError("Unsupported swept coordination solid " + element.Tag)
        return body

    def axes(element):
        return get_local_placement(element.ObjectPlacement) @ get_axis2placement(solid(element).Position)

    if {e.Tag for e in native} != set(level.elements) or len(native) != len(level.elements):
        raise ValueError("Unidentified native distribution body")
    elements = {e.Tag: e for e in native}
    systems = {uid: source for source, members in level.trees.items() for uid in members}
    settings = geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    outer = level.outer_m
    for key, e in elements.items():
        if e.is_a("IfcDuctFitting"):
            if e.Representation or key not in systems:
                raise ValueError("Expected port-only outdoor air fitting " + key)
            position = get_local_placement(e.ObjectPlacement)
            basis = axes(elements[systems[key]])[:2, 0]
            u, v = basis
            position[:2, :2] = np.array([[u, -v], [v, u]])
            item = mm.Manifold.cube((outer,) * 3, center=True).transform(position[:3])
        elif e.is_a("IfcDuctSegment"):
            b = solid(e)
            diameter = b.SweptArea.Radius * 2
            if key in systems:
                if diameter > outer + TOL:
                    raise ValueError("Bore exceeds coordination reserve " + key)
                diameter = outer
            prism = mm.Manifold.cube((diameter, diameter, b.Depth), center=True)
            item = prism.translate((0.0, 0.0, b.Depth / 2)).transform(axes(e)[:3])
        else:
            b = solid(e)
            mesh = geom.create_shape(settings, e)
            points = np.array(mesh.geometry.verts, dtype=np.float64).reshape((-1, 3))
            faces = np.array(mesh.geometry.faces, dtype=np.uint64).reshape((-1, 3))
            item = mm.Manifold(mm.Mesh64(points, faces))
            if abs(item.volume() - b.SweptArea.XDim * b.SweptArea.YDim * b.Depth) > 1e-9:
                raise ValueError("Native box volume mismatch " + key)
        if item.is_empty() or item.volume() <= 0:
            raise ValueError("Empty or invalid native solid " + key)
        yield key, item


def measure(path, level):
    """Independently check the gap and the clearance class of every cross-system pair."""
    try:
        import manifold3d as mm
    except ImportError as exc:
        raise ValueError("Install the pinned BSA clash extra to check native solids") from exc
    import ifcopenshell
    from ifcopenshell.util.unit import calculate_unit_scale

    native = ifcopenshell.open(str(path))
    if calculate_unit_scale(native) != 1:
        raise ValueError("Use the metre-based coordinated IFC")
    items = dict(_solids(native.by_type("IfcDistributionElement"), level, mm))
    boxes = [e.bounding_box() for e in items.values()]
    limit = 1 + dist(
        [min(b[i] for b in boxes) for i in range(3)], [max(b[i] for b in boxes) for i in range(3, 6)]
    )
    errors = []
    for row in level.gaps:
        a, b = items[row["supply"]], items[row["room_air"]]
        gap = a.min_gap(b, limit)
        result = "clear"
        if gap <= TOL or gap < level.clearance_m - TOL:
            result = "overlap" if (a ^ b).volume() > 1e-12 else "clearance"
        if result != row["status"] or abs(gap - row["gap_m"]) > TOL:
            raise ValueError("Native solid disagreement " + row["supply"] + " / " + row["room_air"])
        errors.append(abs(gap - row["gap_m"]))
    return dict(
        ifcopenshell=version("ifcopenshell"),
        manifold3d=version("manifold3d"),
        checked_pairs=len(errors),
        maximum_gap_error_m=max(errors),
        basis="Tessellated IFC boxes and reserved solid prisms around measured ducts and joints.",
    )
