"""Intersect architectural sections with floor and soffit faces in world metres."""

from collections import defaultdict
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
    if reasons:
        return result
    bottom, top = floor["z_m"], upper["z_m"]
    if bottom > base + LEVEL_TOL and not all(
        r["kind"] == "FLOORING" for r in floor["sources"]
    ):
        reasons.append("floor does not match storey datum")
    overlaps = [
        dict(
            guid=row["guid"],
            kind=row["kind"],
            area_m2=part.area,
            low_m=row["low"],
            high_m=row["high"],
        )
        for row, part in visible["body"]
        if min(top, row["high"]) - max(bottom, row["low"]) > GRID
    ]
    if overlaps:
        result["possible_intrusions"] = sorted(overlaps, key=lambda item: item["guid"])
        reasons.append("intervening or stepped body envelope")
    if not reasons:
        result.update(status="bounded", height_m=top - bottom)
    return result


def review(model, sections, levels, rotation):
    """Keep opening subtraction enabled independently of the wall-section settings."""
    import ifcopenshell.geom as geom

    settings = geom.settings()
    settings.set("use-world-coords", True)
    settings.set("disable-opening-subtractions", False)
    records, holds = [], []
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
        bounded=counts["bounded"],
        unresolved=counts["review"],
    )
