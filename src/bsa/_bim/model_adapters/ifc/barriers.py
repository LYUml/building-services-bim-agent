"""Account for IFC products outside the distribution-only exchange projection."""

from bsa.ifc_space_surfaces import read_prism

from ...readback import footprints


def _solid(item, settings):
    from .shapes import profile_rings

    reps = getattr(item.Representation, "Representations", ())
    bodies = [x for rep in reps if rep.RepresentationIdentifier == "Body" for x in rep.Items]
    if len(bodies) != 1:
        raise ValueError("Need one IFC solid per routing obstacle or room: " + item.GlobalId)
    body = bodies[0]
    if body.is_a() == "IfcExtrudedAreaSolid":
        if not profile_rings(body.SweptArea):
            raise ValueError("Unsupported obstacle extrusion " + item.GlobalId)
    elif body.is_a() not in ("IfcPolygonalFaceSet", "IfcTriangulatedFaceSet", "IfcFacetedBrep"):
        raise ValueError("Unsupported obstacle representation " + item.GlobalId)
    try:
        shape, bottom, top, volume, faces = read_prism(
            settings, item, length_tolerance_m=1e-7, area_tolerance_m2=1e-7, allow_voids=True
        )
    except RuntimeError as exc:
        raise ValueError("Unable to measure an IFC product " + item.GlobalId) from exc
    return shape, bottom, top


def measure(path, observation):
    import ifcopenshell
    import ifcopenshell.geom

    native = ifcopenshell.open(str(path))
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    # Door leaves or low windows cannot authorize a duct hole in the wall.
    settings.set("disable-opening-subtractions", True)
    mapped = {n["global_id"]: uid for uid, n in observation.native.items() if n.get("global_id")}
    saved = observation.model
    known = {p.uid: p for p in (*saved.spaces, *saved.architecture)}
    parts = []
    measured = {}
    for item in native.by_type("IfcProduct"):
        if not (item.is_a("IfcElement") or item.is_a("IfcSpace") or item.is_a("IfcProxy")):
            continue
        if item.is_a("IfcFeatureElementSubtraction"):
            continue
        key = item.GlobalId
        if not key or key in measured:
            raise ValueError("Repeated or missing IFC GlobalId")
        uid = mapped.get(key, key)
        shape, bottom, top = _solid(item, settings)
        measured[key] = dict(id=uid, entity=item.is_a(), name=item.Name)
        if uid in known:
            p = known[uid]
            if (
                key not in mapped
                or abs(p.loops_m[0][0][2] - bottom) > 1e-7
                or abs((p.loops_m[0][0][2] + p.height_m) - top) > 1e-7
                or shape.symmetric_difference(footprints.polygon(p)[0]).area > 1e-7
            ):
                raise ValueError("IFC physical solid disagrees with the observed profile " + key)
        else:
            if item.is_a("IfcSpace"):
                raise ValueError("Unaccounted IFC room " + key)
            # A physical door is an obstruction. Only an explicit virtual
            # architectural opening can be used for a conditional crossing.
            parts.append((uid, item.is_a(), shape, bottom, top - bottom))
    if not set(known) <= {row["id"] for row in measured.values()}:
        raise ValueError("Missing IFC room or architectural solid")
    return parts, dict(ifc_products=measured, host_voids_subtracted=False)
