"""Project triangular material meshes onto XY, preserving bounded cleanup evidence."""

GRID_M = 1e-8


def _area_bound(raw):
    return 2 * raw.length * GRID_M + 4 * GRID_M**2


def _within_bounds(raw, shape):
    # Ring vertices include internal seams. Compare filled sets by mutual coverage.
    return (
        raw.buffer(2 * GRID_M).covers(shape)
        and shape.buffer(2 * GRID_M).covers(raw)
        and abs(shape.area - raw.area) <= _area_bound(raw)
    )


def _remove_grid_seams(raw, shape, review):
    """Only fill voids completely covered by the original, unsnapped triangles."""
    from shapely import MultiPolygon, Polygon

    parts = list(shape.geoms) if shape.geom_type == 'MultiPolygon' else [shape]
    covered = []
    for index, part in enumerate(parts):
        keep = []
        for number, ring in enumerate(part.interiors):
            hole = Polygon(ring)
            # No buffer or area threshold here. A ring enclosing a real opening
            # can have its entire boundary on material, while its interior is void.
            if raw.covers(hole):
                covered.append(dict(part=index, ring=number, area_m2=hole.area))
            else:
                keep.append(ring)
        if len(keep) != len(part.interiors):
            parts[index] = Polygon(part.exterior, keep)
    if not covered:
        return shape

    candidate = MultiPolygon(parts) if shape.geom_type == 'MultiPolygon' else parts[0]
    # A hole can contain another island. Never merge parts or relax the bounds.
    accepted = candidate.is_valid and _within_bounds(raw, candidate)
    if review is not None:
        review.append(dict(
            kind='covered_seams_removed' if accepted else 'covered_seams_retained',
            count=len(covered), covered_rings=covered,
            grid_area_error_m2=abs(shape.area - raw.area),
            candidate_area_error_m2=abs(candidate.area - raw.area),
            area_bound_m2=_area_bound(raw),
        ))
    return candidate if accepted else shape


def project(vertices, faces, *, retain_raw_on_cleanup_failure=False, review=None):
    import numpy as np
    from shapely import Polygon, union_all

    v = np.asarray(vertices, dtype=float)
    f = np.asarray(faces)
    if (
        v.ndim != 2 or v.shape[1] != 3 or not np.isfinite(v).all()
        or f.ndim != 2 or f.shape[1] != 3 or not np.issubdtype(f.dtype, np.integer)
        or np.any(f < 0) or np.any(f >= len(v))
    ):
        raise ValueError('Finite native vertices and triangular index faces required')

    if (retain_raw_on_cleanup_failure or review is not None) and not isinstance(review, list):
        raise ValueError('Explicit raw-projection review record required')
    selected = f
    if retain_raw_on_cleanup_failure:
        triangles = v[f, :2]
        edges = triangles[:, 1:] - triangles[:, 0, None]
        areas = abs(edges[:, 0, 0]*edges[:, 1, 1] - edges[:, 0, 1]*edges[:, 1, 0]) / 2
        # Conservative IEEE arithmetic envelope for subtractions and products.
        bound = 32 * np.finfo(float).eps * float(abs(v[:, :2]).max())**2
        omitted = (areas > 0) & (areas <= bound)
        if np.any(omitted):
            review.append(dict(
                kind='projected_roundoff_triangles',
                count=int(omitted.sum()),
                total_area_m2=float(areas[omitted].sum()),
                per_triangle_area_bound_m2=bound,
            ))
        selected = f[areas > bound]

    pieces = [Polygon(v[row, :2]) for row in selected]
    pieces = [p for p in pieces if p.area > 0]
    raw = union_all(pieces)
    shape = union_all(pieces, grid_size=GRID_M)
    if shape.is_empty or not shape.is_valid or shape.geom_type not in ('Polygon', 'MultiPolygon'):
        raise ValueError('Valid positive polygonal XY silhouette required')
    if raw.is_empty or not raw.is_valid or raw.geom_type not in ('Polygon', 'MultiPolygon'):
        raise ValueError('Valid raw polygonal projection required')
    if _within_bounds(raw, shape):
        shape = _remove_grid_seams(raw, shape, review)
    else:
        if not retain_raw_on_cleanup_failure:
            raise ValueError('Projection cleanup exceeds numerical displacement/area bound')
        review.append(dict(kind='raw_retained', reason='Cleanup failed original displacement/area bound'))
        shape = raw
    return list(shape.geoms) if shape.geom_type == 'MultiPolygon' else [shape]
