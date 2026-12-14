"""Compare explicit IFC plan outlines with space bodies and declared areas.

Adapted space_geometry_settings, _polygon_from_edges and space_outline_polygon
from ifc2plan (MIT). See upstream.json and ifc2plan.LICENSE.
Copyright (c) 2024 Burak Yildiz
Copyright (c) 2026 Data Refinery Lab
"""

import math

import ifcopenshell
import ifcopenshell.geom as geom
from ifcopenshell.util import shape
import numpy as np
import shapely as sh
from shapely import affinity

from . import ifc_section

GRID = 1e-6


def space_geometry_settings():
    # Pass just the nominated representation. A combined Body + FootPrint
    # mesh can include the edges of all the vertical faces as well.
    settings = geom.settings()
    settings.set("use-world-coords", True)
    settings.set("weld-vertices", True)
    settings.set("dimensionality", ifcopenshell.ifcopenshell_wrapper.CURVES)
    return settings


def polygon_from_edges(verts, edges):
    """Trace actual edges. Keep internal holes and reject fragmented evidence."""
    if (
        verts.ndim != 2
        or verts.shape[1] != 3
        or len(verts) < 3
        or edges.ndim != 2
        or edges.shape[1] != 2
        or len(edges) < 3
        or not np.issubdtype(edges.dtype, np.integer)
        or edges.min() < 0
        or edges.max() >= len(verts)
        or not np.isfinite(verts).all()
        or np.ptp(verts[:, 2]) > GRID
    ):
        raise ValueError("Expected horizontal FootPrint edges in world coordinates")
    lines = [sh.LineString([verts[a][:2], verts[b][:2]]) for a, b in edges]
    if any(line.length <= GRID for line in lines):
        raise ValueError("Degenerate FootPrint edge")
    merged = sh.union_all(lines)
    if abs(math.fsum(line.length for line in lines) - merged.length) > GRID:
        raise ValueError("Overlapping FootPrint edges")
    parts, cuts, dangles, invalid = sh.polygonize_full(sh.get_parts(merged))
    if any(not x.is_empty for x in (cuts, dangles, invalid)):
        raise ValueError("Open or invalid FootPrint")
    rings = [sh.Polygon(p.exterior) for p in sh.get_parts(parts)]
    if not rings or any(not r.is_valid or r.area <= 1e-6 for r in rings):
        raise ValueError("Invalid FootPrint ring")
    outline = sh.union_all(ifc_section.assemble(rings))
    if not isinstance(outline, sh.Polygon) or not outline.is_valid:
        raise ValueError("Disconnected FootPrint")
    return outline, float(verts[0, 2])


def representations(space):
    reps = space.Representation.Representations if space.Representation else ()
    return [
        r for r in reps if (r.RepresentationIdentifier or "").casefold() == "footprint"
    ]


def space_outline_polygon(space, settings, reps):
    if len(reps) != 1:
        raise ValueError("A single explicit FootPrint representation is required")
    raw = geom.create_shape(settings, space, reps[0])
    return polygon_from_edges(
        shape.get_vertices(raw.geometry), shape.get_edges(raw.geometry)
    )


def matching(p, quantities):
    # Numerical comparison only. A match to gross area cannot certify net area.
    return sorted(
        k
        for k, values in quantities.items()
        if len(values) == 1 and abs(values[0]["m2"] - p.area) <= (1 + p.length) * GRID
    )


def room_storey(item, rel):
    """Follow a unique explicit containment through spaces. Do not guess by Z."""
    container = rel.get_container(item)
    if not container or not container.is_a("IfcSpace"):
        return container, None
    direct = item.ContainedInStructure or ()
    if len(direct) != 1 or direct[0].RelatingStructure != container:
        return None, None
    trail = [direct[0].GlobalId]
    visited = set()
    while container.is_a("IfcSpace"):
        if container.id() in visited:
            return None, None
        visited.add(container.id())
        links = container.Decomposes or ()
        if len(links) != 1 or not links[0].is_a("IfcRelAggregates"):
            return None, None
        trail.append(links[0].GlobalId)
        container = links[0].RelatingObject
    return container, trail


def assess(item, reps, settings, quantities, rotation, section, error):
    """Retain both readings for review. Neither a plan nor a quantity proves a room solid."""
    info = dict(
        status="review",
        body_m2=section.area if section is not None else None,
        body_error=error,
        quantities=quantities,
        representations=[r.id() for r in reps],
        confirmed_height=False,
    )
    try:
        p, z = space_outline_polygon(item, settings, reps)
    except (RuntimeError, ValueError) as exc:
        info.update(reason=str(exc) or "Cannot read FootPrint")
        return None, info
    info.update(
        plan_m2=p.area,
        plane_m=z,
        matches=matching(p, quantities),
        wkt=affinity.rotate(p, rotation, origin=(0, 0)).wkt,
        holes=len(p.interiors),
    )
    if section is not None:
        info.update(
            body_wkt=affinity.rotate(section, rotation, origin=(0, 0)).wkt,
            symmetric_difference_m2=section.symmetric_difference(p).area,
        )
    info["reason"] = (
        "FootPrint agrees with a declared area. Check vertical profile and boundaries."
        if info["matches"]
        else "FootPrint has no unique matching floor quantity. Check source geometry and quantity basis."
    )
    return p, info


def space(item, body_settings, curve_settings, quantities, rotation, reviews):
    """Prefer the cut when supported. Retain a separate plan even on a failed cut."""
    try:
        result = ifc_section.body(body_settings, item)
    except (RuntimeError, ValueError) as exc:
        error = str(exc) or "Unavailable space body"
        result = None
    else:
        error = None
        if not quantities or matching(result[0], quantities):
            return result

    reps = representations(item)
    if not reps:
        if result is None:
            raise ValueError(error)
        return result

    plan, info = assess(
        item,
        reps,
        curve_settings,
        quantities,
        rotation,
        result[0] if result else None,
        error,
    )
    reviews[item.GlobalId] = info
    info.update(step=item.id(), label=item.LongName)
    if result is not None:
        # A sloping room can have a different section at every elevation.
        # Show both geometries without changing the body measurement.
        info.update(source="body", bottom_m=result[1], extent_m=result[2])
        return result
    if plan is None:
        raise ValueError(error)
    try:
        mesh = ifc_section.geometry(body_settings, item)
        low, high = map(float, mesh.bounds[:, 2])
    except (ValueError, RuntimeError) as exc:
        raise ValueError("FootPrint only. Check space elevations.") from exc
    if high - low <= GRID or abs(low - info["plane_m"]) > GRID:
        raise ValueError("Unverified FootPrint and body elevations")
    info.update(source="plan", bottom_m=low, extent_m=high - low)
    return plan, low, high - low, "footprint", item.GlobalId


def selected_holds(data, selected):
    return sorted(data.get("area_review", {}).keys() & set(selected))


def height_evidence(space, scale, row):
    """Keep height quantities distinct from body extent and clear height."""
    values = []
    for link in space.IsDefinedBy or ():
        if not link.is_a("IfcRelDefinesByProperties"):
            continue
        source = link.RelatingPropertyDefinition
        if not source.is_a("IfcElementQuantity") or source.Name not in (
            "BaseQuantities",
            "Qto_SpaceBaseQuantities",
        ):
            continue
        for t in source.Quantities:
            if not t.is_a("IfcQuantityLength") or t.Name != "Height":
                continue
            if t.Unit:
                from ifcopenshell.util import unit

                if not t.Unit.is_a("IfcSIUnit") or t.Unit.Name != "METRE":
                    continue
                factor = unit.get_prefix_multiplier(t.Unit.Prefix)
            else:
                factor = scale
            value = t.LengthValue * factor
            if math.isfinite(value) and value > 0:
                values.append(dict(step=t.id(), m=value))
    row["heights"] = values
    if len(values) == 1 and "extent_m" in row:
        row["height_difference_m"] = row["extent_m"] - values[0]["m"]
