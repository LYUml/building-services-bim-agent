"""Test an explicitly assumed overhead reserve against horizontal IFC layer stacks."""

import math

import shapely as sh

from . import ifc_section, ifc_vertical as faces


def request(building, b):
    cfg = b.get("ifc", {})
    if "ceiling_study" not in cfg:
        return None
    spec = cfg["ceiling_study"]
    if (
        not isinstance(spec, dict)
        or set(spec) != {"basis", "source", "air_layers", "reserved_m"}
        or spec["basis"] != "assumption"
        or not isinstance(spec["source"], str)
        or not spec["source"].isprintable()
        or not spec["source"].strip()
        or len(spec["source"]) > 240
    ):
        raise ValueError("Describe the assumed overhead space and its source")
    names, offsets = spec["air_layers"], spec["reserved_m"]
    if (
        not isinstance(names, list)
        or not names
        or not all(isinstance(n, str) and n.strip() and n.isprintable() for n in names)
        or len(set(names)) != len(names)
        or not isinstance(offsets, dict)
        or set(offsets) - {v["guid"] for v in building["ifc_rooms"].values()}
        or any(
            type(v) not in (int, float) or not math.isfinite(v) or v < 0
            for v in offsets.values()
        )
    ):
        raise ValueError(
            "Use explicit IFC material names and nonnegative reserves by space GUID"
        )
    return spec


def layer(slab, scale, names, bottom, top):
    """Resolve AXIS3 in the solid's frame, which may point down in world space."""
    from ifcopenshell.util.element import get_material
    from ifcopenshell.util.placement import get_axis2placement, get_local_placement

    items = [
        x
        for r in slab.Representation.Representations
        if r.RepresentationIdentifier == "Body"
        for x in r.Items
    ]
    usage = get_material(slab)
    if (
        len(items) != 1
        or not items[0].is_a("IfcExtrudedAreaSolid")
        or not usage
        or not usage.is_a("IfcMaterialLayerSetUsage")
        or usage.LayerSetDirection != "AXIS3"
        or usage.DirectionSense not in ("POSITIVE", "NEGATIVE")
    ):
        raise ValueError("Check solid and layer set usage")
    solid = items[0]
    basis = get_local_placement(slab.ObjectPlacement)
    if solid.Position:
        basis = basis @ get_axis2placement(solid.Position)
    axis = float(basis[2, 2])
    start = float(basis[2, 3]) * scale
    direction = solid.ExtrudedDirection.DirectionRatios
    if (
        not math.isclose(abs(axis), 1, abs_tol=1e-9)
        or len(direction) != 3
        or direction[0]
        or direction[1]
        or not direction[2]
    ):
        raise ValueError("Inclined slab or extrusion")
    end = start + axis * math.copysign(solid.Depth * scale, direction[2])
    first = start + usage.OffsetFromReferenceLine * scale * axis
    level = first
    step = axis if usage.DirectionSense == "POSITIVE" else -axis
    options = []
    for i, item in enumerate(usage.ForLayerSet.MaterialLayers, 1):
        width = item.LayerThickness * scale
        if (
            not math.isfinite(width)
            or width <= 0
            or item.is_a("IfcMaterialLayerWithOffsets")
        ):
            raise ValueError("Check variable layer thickness")
        edge = level + step * width
        if item.Material and item.Material.Name in names:
            low, high = sorted((edge, level))
            options.append(
                dict(
                    material=item.Material.Name,
                    ordinal=i,
                    low_m=round(low, 7),
                    high_m=round(high, 7),
                )
            )
        level = edge
    for pair in ((start, end), (first, level)):
        if not all(
            abs(a - b) <= faces.GRID
            for a, b in zip(sorted(pair), (bottom, top), strict=True)
        ):
            raise ValueError("Layer set and slab faces disagree")
    if len(options) != 1:
        raise ValueError("No unique candidate air layer in slab")
    return dict(
        reference_m=round(start, 7),
        axis_z=round(axis, 8),
        sense=usage.DirectionSense,
        offset_m=round(usage.OffsetFromReferenceLine * scale, 7),
        **options[0],
    )


def match(room, slabs):
    """Allow adjacent slabs. A common interval must exist over the whole room."""
    p = sh.set_precision(sh.from_wkt(room["wkt"]), faces.GRID)
    if not isinstance(p, sh.Polygon) or p.is_empty or not p.is_valid:
        raise ValueError("Check the room boundary")
    ceiling = room["z"] + room["h"]
    pieces = []
    mask = sh.Polygon()
    for guid, rows, evidence in slabs:
        body = rows[0]
        if (
            not body["low"] - faces.LEVEL_TOL
            <= ceiling
            <= body["high"] + faces.LEVEL_TOL
        ):
            continue
        clip = body["p"].intersection(p)
        if clip.area <= faces.MIN_AREA:
            continue
        if "reason" in evidence:
            raise ValueError(guid + " " + evidence["reason"])
        if abs(body["low"] - ceiling) > faces.LEVEL_TOL or not all(
            any(
                t["role"] == role
                and abs(t["z"] - height) <= faces.GRID
                and t["p"].covers(clip)
                for t in rows
            )
            for role, height in (("soffit", body["low"]), ("floor", body["high"]))
        ):
            raise ValueError("Partial or stepped overhead slab " + guid)
        if mask.intersection(clip).area > faces.MIN_AREA:
            raise ValueError("Overlapping slabs at ceiling")
        mask = mask.union(clip)
        pieces.append(dict(slab=guid, area_m2=round(clip.area, 6), **evidence))
    if not pieces or p.difference(mask).area > faces.MIN_AREA:
        raise ValueError("Incomplete overhead slab coverage")
    low = max(x["low_m"] for x in pieces)
    high = min(x["high_m"] for x in pieces)
    if high <= low:
        raise ValueError("No continuous candidate layer across the room")
    return dict(low_m=low, high_m=high, pieces=sorted(pieces, key=lambda x: x["slab"]))


def collect(model, building, scale, names):
    import ifcopenshell.geom as geom

    settings = geom.settings()
    settings.set("use-world-coords", True)
    settings.set("disable-opening-subtractions", False)
    ceilings = [z["z"] + z["h"] for z in building["zones"]]
    slabs = []
    seen = set()
    for slab in model.by_type("IfcSlab"):
        if not slab.Representation and slab.IsDecomposedBy:
            continue
        mesh = ifc_section.geometry(settings, slab)
        bottom, top = map(float, mesh.bounds[:, 2])
        if not any(
            bottom - faces.LEVEL_TOL <= z <= top + faces.LEVEL_TOL for z in ceilings
        ):
            continue
        guid = slab.GlobalId
        if not guid or guid in seen:
            raise ValueError("Ambiguous overhead slab identity")
        seen.add(guid)
        rows = list(
            faces.surfaces(mesh, guid, "IfcSlab", building["rotation_to_north_deg"])
        )
        try:
            evidence = layer(slab, scale, names, bottom, top)
        except (RuntimeError, ValueError) as exc:
            evidence = dict(reason=str(exc))
        slabs.append((guid, rows, evidence))
    return slabs


def screen(path, building, scale, b):
    import ifcopenshell

    spec = request(building, b)
    doc = dict(
        ifc_sha256=building["ifc_sha256"], study=spec, field_verified=False, rooms={}
    )
    try:
        slabs = collect(
            ifcopenshell.open(str(path)), building, scale, spec["air_layers"]
        )
    except (ValueError, RuntimeError) as exc:
        return dict(doc, reason=str(exc))
    for room in building["zones"]:
        guid = building["ifc_rooms"][room["id"]]["guid"]
        try:
            evidence = match(room, slabs)
        except ValueError as exc:
            evidence = dict(reason=str(exc))
        doc["rooms"][guid] = evidence
    return doc
