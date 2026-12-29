"""Locate observed outlet points against independent footprints, including voids."""

from collections import Counter


def locate_terminals(model, footprints, *, boundary_m):
    from shapely import Point, STRtree

    from .model import number

    if number(boundary_m) < 0:
        raise ValueError("Nonnegative location tolerance required")
    # Every value is a measured (Shapely polygon, base elevation, height) triple.
    ids = sorted(footprints)
    tree = STRtree([footprints[uid][0] for uid in ids])
    records = []
    for terminal in sorted(model.elements, key=lambda e: e.uid):
        if terminal.role != "terminal":
            continue
        position = terminal.origin_m
        matches = []
        uncertain = []
        if position is not None:
            x, y, z = position
            point = Point(x, y)
            for i in tree.query(point, predicate="dwithin", distance=boundary_m):
                uid = ids[i]
                outline, base, height = footprints[uid]
                if not base - boundary_m <= z <= base + height + boundary_m:
                    continue
                if outline.boundary.distance(point) <= boundary_m or z < base or z > base + height:
                    uncertain.append(uid)
                elif outline.contains(point):
                    matches.append(uid)
        if position is None:
            result = "missing_origin"
        elif uncertain or len(matches) > 1:
            result = "ambiguous"
        elif not matches:
            result = "outside"
        else:
            result = "located"
        records.append(
            dict(
                uid=terminal.uid,
                mark=terminal.mark,
                origin_m=position,
                status=result,
                candidates=sorted(matches + uncertain),
                space=matches[0] if result == "located" else None,
            )
        )
    return dict(
        counts=dict(Counter(r["status"] for r in records)),
        records=records,
        boundary_m=boundary_m,
        scope="Observed terminal insertion points within vertical room prisms. Served zones and coverage need separate design evidence.",
    )
