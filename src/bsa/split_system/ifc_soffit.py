"""Keep a partial structural edge visible, even in an explicit coordination study."""

import math

import shapely as sh
from shapely import affinity

from .ifc_faces import GRID


def trace(area, faces, z):
    """Recognise one straight perimeter strip. Never fill or snap a gap away."""
    if area.geom_type != "Polygon" or area.interiors:
        return None
    geometries = [row["p"] for row, _ in faces if abs(row["z"] - z) <= GRID]
    if len(geometries) != 1 or len(faces) != 1:
        return None
    face = geometries[0]
    missing = sh.difference(area, face, grid_size=GRID)
    if missing.geom_type != "Polygon" or missing.is_empty or missing.interiors:
        return None
    box = missing.minimum_rotated_rectangle
    if (
        not isinstance(box, sh.Polygon)
        or missing.symmetric_difference(box).area > GRID**2
    ):
        return None
    ends = list(box.exterior.coords)
    sides = [sh.LineString([a, b]) for a, b in zip(ends, ends[1:])]
    length = max(v.length for v in sides)
    depth = min(v.length for v in sides)
    if not length > depth > GRID:
        return None
    for i, line in enumerate(sides):
        if abs(line.length - length) > GRID:
            continue
        opposite = sides[(i + 2) % 4]
        if area.boundary.buffer(GRID).covers(line) and face.boundary.buffer(
            GRID
        ).covers(opposite):
            return dict(
                gap_ifc_m=sh.to_wkt(missing, rounding_precision=-1),
                length_m=length,
                width_m=depth,
            )
    return None


def reserve(data, info, section, outline, gap):
    """Only the project setback can absorb an edge strip. Keep additional clearance."""
    ref = info.get("soffit_edge")
    if (
        not ref
        or data["vertical_review"]["pending"]
        or info["status"] != "review"
        or info["reasons"] != ["partial soffit face"]
        or not info["floor"]["complete"]
        or info["soffit"]["complete"]
        or "ceiling_limit" in info
        or "possible_intrusions" in info
        or not math.isfinite(gap)
        or gap <= 0
        or ref["width_m"] > gap + 1e-9
    ):
        raise ValueError("Soffit edge exceeds clearance or requires review")
    strip = affinity.rotate(
        sh.from_wkt(ref["gap_ifc_m"]), section["output_rotation_deg"], origin=(0, 0)
    )
    if (
        not math.isclose(strip.area, info["soffit"]["uncovered_m2"], abs_tol=1e-9)
        or not outline.buffer(GRID).covers(strip)
        or strip.intersects(outline.buffer(-gap - GRID))
    ):
        raise ValueError("Gap outside the room perimeter setback")
    keep = strip.buffer(gap, join_style="mitre").intersection(outline).simplify(GRID)
    if not (
        isinstance(keep, sh.Polygon)
        and keep.is_valid
        and not keep.interiors
        and keep.minimum_clearance > 0.001
        and keep.area < outline.area
        and keep.buffer(GRID).covers(strip)
    ):
        raise ValueError("No simple setback to reserve")
    return dict(
        status="review",
        length_m=ref["length_m"],
        width_m=ref["width_m"],
        gap_m2=strip.area,
        clearance_m=gap,
        strip_wkt=sh.to_wkt(strip, rounding_precision=-1),
        wkt=sh.to_wkt(keep, rounding_precision=-1),
        soffit_m=info["soffit"]["z_m"],
        z_m=info["floor"]["z_m"],
        height_m=info["soffit"]["z_m"] - info["floor"]["z_m"],
    )
