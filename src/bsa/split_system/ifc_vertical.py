"""Intersect architectural sections with floor and soffit faces in world metres."""

from collections import defaultdict
from itertools import combinations
from math import isfinite

import numpy as np
import shapely as sh
from shapely import affinity

from . import ifc_section
from .ifc_faces import GRID

# Model coordinate comparisons only. These are not construction tolerances.
LEVEL_TOL = 0.001
MIN_AREA = GRID**2
SCOPE = (
    "Plan support and soffit from horizontal IFC faces. Excludes finishes without "
    "an identified function, unmodelled services and site deviations. Check use, "
    "access, installation allowances and suspended ceilings separately."
)


def _polygon(triangles, rotation):
    polygons = sh.polygons(triangles[:, :, :2])
    projected = sh.union_all(polygons[sh.area(polygons) > MIN_AREA], grid_size=GRID)
    return sh.set_precision(affinity.rotate(projected, rotation, origin=(0, 0)), GRID)


def ceiling_plane(mesh, guid, rotation):
    """A planar ceiling sheet restricts headroom. It cannot supply a slab face."""
    low, high = map(float, mesh.bounds[:, 2])
    if (
        high - low > GRID
        or not mesh.is_winding_consistent
        or not np.all(np.abs(mesh.face_normals[:, 2]) > 0.999999)
    ):
        raise ValueError("Check non-horizontal or inconsistent ceiling surface")
    faces = sh.polygons(mesh.triangles[:, :, :2])
    area = sh.area(faces)
    if (
        np.any(area <= MIN_AREA)
        or not np.isfinite(area).all()
        or abs(float(area.sum()) - sh.union_all(faces).area) > MIN_AREA
    ):
        raise ValueError("Check overlapping or degenerate ceiling surface")
    p = _polygon(mesh.triangles, rotation)
    if p.is_empty or not p.is_valid or p.area <= MIN_AREA:
        raise ValueError("No usable ceiling surface")
    return dict(guid=guid, kind="CEILING", role="limit", p=p, z=low)


def sheet_representation(e):
    reps = [
        r
        for r in e.Representation.Representations
        if r.RepresentationIdentifier == "Body"
    ]
    return (
        len(reps) == 1
        and reps[0].RepresentationType == "SurfaceModel"
        and all(item.is_a("IfcFaceBasedSurfaceModel") for item in reps[0].Items)
    )


def surfaces(mesh, guid, kind, rotation):
    """Only outward, horizontal faces of a closed solid can establish a datum."""
    triangles = mesh.triangles
    base, top = map(float, mesh.bounds[:, 2])
    bounds = _polygon(triangles, rotation)
    if bounds.is_empty or not bounds.is_valid or top <= base:
        raise ValueError("No bulk geometry for vertical review")
    yield dict(guid=guid, kind=kind, role="body", p=bounds, low=base, high=top)
    if kind not in {"IfcSlab", "IfcRoof", "FLOORING", "CEILING"}:
        return
    if not mesh.is_volume:
        raise ValueError("Open or inverted shell cannot establish horizontal faces")
    z = triangles[:, :, 2]
    flat = np.ptp(z, axis=1) <= GRID
    elevations = z.mean(axis=1).round(6)
    for role, sign in (("floor", 1), ("soffit", -1)):
        if (kind in ("IfcRoof", "CEILING") and sign == 1) or (
            kind == "FLOORING" and sign == -1
        ):
            continue
        eligible = flat & (mesh.face_normals[:, 2] * sign > 0.999999)
        for height in np.unique(elevations[eligible]):
            p = _polygon(triangles[eligible & (elevations == height)], rotation)
            if not p.is_empty:
                yield dict(guid=guid, kind=kind, role=role, p=p, z=float(height))


def _plane(matches, area, role):
    if not matches:
        return None
    z = (max if role == "floor" else min)(row["z"] for row, _ in matches)
    selected = [(row, part) for row, part in matches if abs(row["z"] - z) <= GRID]
    # A clipped face can contain an area and a separate line along a jamb.
    # Compare the cell against the union of the original planar faces.
    cover = sh.union_all([row["p"] for row, _ in selected], grid_size=GRID)
    lost = sh.difference(area, cover, grid_size=GRID).area
    return dict(
        z_m=z,
        uncovered_m2=lost,
        complete=lost <= MIN_AREA,
        sources=sorted(
            [
                dict(guid=row["guid"], kind=row["kind"], area_m2=part.area)
                for row, part in selected
            ],
            key=lambda x: (x["guid"], x["area_m2"]),
        ),
    )


def interval(area, base, cut, above, records):
    """Keep holes, stepped faces, intervening structure and missing planes visible."""
    if (
        base is None
        or not isfinite(base)
        or not base < cut
        or above is not None
        and above <= cut
    ):
        return dict(status="review", reasons=["unresolved storey elevations"])
    visible = defaultdict(list)
    for row in records:
        if row["role"] == "floor" and not (base - LEVEL_TOL <= row["z"] < cut):
            continue
        if row["role"] == "soffit" and not (
            cut < row["z"] and (above is None or row["z"] <= above + LEVEL_TOL)
        ):
            continue
        part = sh.intersection(area, row["p"], grid_size=GRID)
        if part.area > MIN_AREA:
            visible[row["role"]].append((row, part))
    floor = _plane(visible["floor"], area, "floor")
    upper = _plane(visible["soffit"], area, "soffit")
    reasons = []
    result = dict(status="review", floor=floor, soffit=upper, reasons=reasons)
    for name, plane in (("floor", floor), ("soffit", upper)):
        if not plane:
            reasons.append("no " + name + " face")
        elif not plane["complete"]:
            reasons.append("partial " + name + " face")
    if reasons and reasons != ["partial soffit face"]:
        return result
    bottom, top = floor["z_m"], upper["z_m"]
    if bottom > base + LEVEL_TOL and not all(
        r["kind"] == "FLOORING" for r in floor["sources"]
    ):
        reasons.append("floor does not match storey datum")
    sheets = [(row, part) for row, part in visible["limit"] if bottom < row["z"] < top]
    if sheets:
        plane = _plane(sheets, area, "limit")
        result["ceiling_limit"] = plane
        if not plane["complete"] or plane["uncovered_m2"] > 0:
            reasons.append("partial ceiling surface")
        # Intersections are on the survey grid. The unsnapped area of an
        # oblique room can differ even with a single fully covering sheet.
        sections = [
            part for row, part in sheets if abs(row["z"] - plane["z_m"]) <= GRID
        ]
        if any(
            sh.intersection(a, b, grid_size=GRID).area > MIN_AREA
            for a, b in combinations(sections, 2)
        ):
            reasons.append("overlapping ceiling surfaces")
        if plane["z_m"] <= cut or top - plane["z_m"] < 0.003:
            reasons.append("check ceiling surface elevation")
        if len(plane["sources"]) != len({r["guid"] for r in plane["sources"]}):
            reasons.append("ambiguous ceiling identity")
        if not reasons:
            # Require both structural faces independently. Keep the full
            # overhead interval unavailable, including every clash above it.
            top = plane["z_m"]
    overlaps = [
        dict(
            guid=row["guid"],
            kind=row["kind"],
            area_m2=part.area,
            low_m=row["low"],
            high_m=row["high"],
        )
        for row, part in visible["body"]
        if min(upper["z_m"], row["high"]) - max(bottom, row["low"]) > GRID
    ]
    if top < upper["z_m"]:
        result["overhead_bodies"] = sorted(
            [item for item in overlaps if item["low_m"] >= top],
            key=lambda item: item["guid"],
        )
        overlaps = [item for item in overlaps if item["low_m"] < top]
    if overlaps:
        result["possible_intrusions"] = sorted(overlaps, key=lambda item: item["guid"])
        reasons.append("intervening or stepped body envelope")
    if reasons == ["partial soffit face"] and not sheets:
        from . import ifc_soffit

        edge = ifc_soffit.trace(area, visible["soffit"], upper["z_m"])
        if edge:
            result["soffit_edge"] = edge
    if not reasons:
        result.update(
            status="limited" if sheets else "bounded", height_m=upper["z_m"] - bottom
        )
        if sheets:
            result["below_ceiling_m"] = top - bottom
    return result


def review(model, sections, levels, rotation):
    """Keep opening subtraction enabled independently of the wall-section settings."""
    import ifcopenshell.geom as geom

    settings = geom.settings()
    settings.set("use-world-coords", True)
    settings.set("disable-opening-subtractions", False)
    records, holds, planes = [], [], []
    for cls in (
        "IfcSlab",
        "IfcRoof",
        "IfcCovering",
        "IfcBeam",
        "IfcStairFlight",
        "IfcRampFlight",
    ):
        for e in model.by_type(cls):
            kind = getattr(e, "PredefinedType", None) if cls == "IfcCovering" else cls
            if not kind or cls == "IfcCovering" and kind not in ("CEILING", "FLOORING"):
                continue
            if not e.Representation and cls == "IfcRoof" and e.IsDecomposedBy:
                continue
            try:
                mesh = ifc_section.geometry(settings, e)
                if kind == "CEILING" and sheet_representation(e) and not mesh.is_volume:
                    plane = ceiling_plane(mesh, e.GlobalId, rotation)
                    records.append(plane)
                    planes.append(
                        dict(
                            guid=e.GlobalId,
                            step=e.id(),
                            z_m=plane["z"],
                            area_m2=plane["p"].area,
                        )
                    )
                    continue
                records.extend(surfaces(mesh, e.GlobalId, kind, rotation))
            except (ValueError, RuntimeError, sh.errors.GEOSException) as exc:
                holds.append(dict(guid=e.GlobalId, kind=kind, reason=str(exc)))
    index = sh.STRtree([v["p"] for v in records])
    counts = defaultdict(int)
    for key, section in sections.items():
        base = levels.get(key, {}).get("z_m")
        above = min(
            (
                s["z_m"]
                for s in levels.values()
                if base is not None
                and s["z_m"] is not None
                and s["z_m"] > base + LEVEL_TOL
            ),
            default=None,
        )
        for cell in section["cells"]:
            p = sh.from_wkt(cell["wkt"])
            rows = [records[i] for i in index.query(p, predicate="intersects")]
            try:
                info = interval(p, base, section["cut_m"], above, rows)
                if info["status"] != "review" and any(
                    h["kind"] == "CEILING" for h in holds
                ):
                    info.update(
                        status="review", reasons=["unresolved ceiling geometry"]
                    )
            except sh.errors.GEOSException as exc:
                info = dict(
                    status="review", reasons=["Vertical overlay failed. " + str(exc)]
                )
            cell["vertical"] = info
            counts[info["status"]] += 1
    return dict(
        scope=SCOPE,
        level_tolerance_m=LEVEL_TOL,
        pending=holds,
        **(dict(ceiling_surfaces=planes, limited=counts["limited"]) if planes else {}),
        bounded=counts["bounded"],
        unresolved=counts["review"],
    )
