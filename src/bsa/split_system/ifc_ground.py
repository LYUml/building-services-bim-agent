"""Screen lowest occupied floors against actual slab faces and the IFC terrain."""

import math
import numpy as np
import shapely as sh
from . import ifc_section, ifc_vertical as faces


def terrain(mesh, rotation):
    """Accept one horizontal terrain sheet. Holes and incomplete faces matter."""
    low, high = map(float, mesh.bounds[:, 2])
    if not math.isfinite(high - low) or high - low > faces.GRID:
        raise ValueError("Site is not a single horizontal plane")
    p = faces._polygon(mesh.triangles, rotation)
    if p.is_empty or not p.is_valid:
        raise ValueError("No site surface")
    return p, round(low, 6)


def match(room, surface, slabs):
    area = sh.set_precision(sh.from_wkt(room["wkt"]), faces.GRID)
    if (
        area.is_empty
        or not area.is_valid
        or not isinstance(area, sh.Polygon)
        or area.interiors
    ):
        raise ValueError("Review the room boundary")
    site, grade = surface
    if not site.covers(area):
        raise ValueError("Site surface does not cover the floor")
    candidates = []
    for guid, records, layers in slabs:
        tops = [
            t
            for t in records
            if t["role"] == "floor"
            and abs(t["z"] - room["z"]) <= faces.LEVEL_TOL
            and t["p"].intersection(area).area > faces.MIN_AREA
        ]
        if not tops:
            continue
        bottoms = [
            t
            for t in records
            if t["role"] == "soffit" and t["p"].intersection(area).area > faces.MIN_AREA
        ]
        if (
            len(tops) != 1
            or len(bottoms) != 1
            or not all(t["p"].covers(area) for t in tops + bottoms)
        ):
            raise ValueError("Partial, pierced or stepped floor slab")
        top, bottom = tops[0]["z"], bottoms[0]["z"]
        if bottom >= top or grade >= top:
            raise ValueError("Review buried or inverted slab")
        candidates.append(
            dict(
                slab=guid,
                top_m=top,
                underside_m=bottom,
                grade_m=grade,
                gap_m=round(bottom - grade, 6),
                depth_m=round(top - bottom, 6),
                layers=layers,
                area_m2=area.area,
                perimeter_m=sum(
                    math.dist(e["a"], e["b"]) for e in room["edges"] if e["out"]
                ),
            )
        )
    if len(candidates) != 1:
        raise ValueError("No unique supporting slab")
    return candidates[0]


def build(model, building, scale):
    import ifcopenshell.geom as geom
    from ifcopenshell.util.element import get_material

    sites = model.by_type("IfcSite")
    if len(sites) != 1 or sites[0].GlobalId != building.get("site"):
        raise ValueError("No unique building site")
    settings = geom.settings()
    settings.set("use-world-coords", True)
    settings.set("disable-opening-subtractions", False)
    rotation = building["rotation_to_north_deg"]
    level = terrain(ifc_section.geometry(settings, sites[0]), rotation)
    slabs = []
    seen = set()
    rooms = [r for r in building["zones"] if r["base"]]
    for slab in model.by_type("IfcSlab"):
        if not slab.Representation and slab.IsDecomposedBy:
            continue
        mesh = ifc_section.geometry(settings, slab)
        if not any(
            np.any(np.abs(mesh.vertices[:, 2] - r["z"]) <= faces.LEVEL_TOL)
            for r in rooms
        ):
            continue
        guid = slab.GlobalId
        if not guid or guid in seen:
            raise ValueError("Ambiguous floor identity")
        seen.add(guid)
        surfaces = list(faces.surfaces(mesh, guid, "IfcSlab", rotation))
        material = get_material(slab, should_skip_usage=True)
        layers = []
        if material and material.is_a("IfcMaterialLayerSet"):
            layers = [
                dict(
                    name=layer.Material.Name if layer.Material else None,
                    thickness_m=round(layer.LayerThickness * scale, 7),
                )
                for layer in material.MaterialLayers
            ]
        slabs.append((guid, surfaces, layers))
    result = {}
    for room in rooms:
        try:
            evidence = match(room, level, slabs)
        except ValueError as exc:
            evidence = dict(reason=str(exc))
        result[room["id"]] = evidence
    return result


def screen(path, building, scale):
    """A small separation is a reason to study ground coupling, never proof of it."""
    import ifcopenshell

    result = dict(
        ifc_sha256=building["ifc_sha256"], site=building["site"], field_verified=False
    )
    try:
        result["rooms"] = build(ifcopenshell.open(str(path)), building, scale)
    except (RuntimeError, ValueError) as exc:
        result.update(rooms={}, reason=str(exc))
    return result
