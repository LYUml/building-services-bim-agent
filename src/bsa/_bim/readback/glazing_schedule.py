"""Locate each pane along one measured wall, independently of the sheet or host."""

from math import dist, fsum, isclose

from .glazing import canonical_footprint, locate
from .prism_faces import surfaces


def _pane(reference, uid, record, wall_start, wall_end, ceiling):
    a, b, c, _ = record["polygon_m"]
    length = dist(wall_start, wall_end)
    width = dist(a, b)
    height = dist(b, c)
    left = dist(a[:2], wall_start[:2])
    right = dist(b[:2], wall_end[:2])
    sill = a[2] - wall_start[2]
    head = c[2] - wall_start[2]
    if not isclose(left + width + right, length, abs_tol=1e-7, rel_tol=0) or not isclose(
        width * height, record["area_m2"], abs_tol=1e-7, rel_tol=1e-9
    ):
        raise ValueError("Net glass dimensions disagree with the parent wall: " + uid)
    return dict(
        mark=reference,
        uid=uid,
        polygon_m=record["polygon_m"],
        left_m=left,
        right_m=right,
        width_m=width,
        height_m=height,
        sill_m=sill,
        head_m=head,
        above_m=ceiling - c[2],
        area_m2=width * height,
    )


def _walls(space, shape, panes, wall_index, glass_index):
    floor = space.loops_m[0][0][2]
    ceiling = floor + space.height_m
    by_id = {}
    for uid, item in panes.items():
        by_id.setdefault(item["face"], []).append((uid, item))
    for i, (role, points) in enumerate(surfaces(shape, floor, ceiling)):
        if role != "wall" or i not in by_id:
            continue
        a, b = points[:2]
        length = dist(a, b)
        axis = tuple((v - u) / length for u, v in zip(a[:2], b[:2], strict=True))
        ordered = sorted(
            by_id.pop(i),
            key=lambda pair: (dist(a[:2], pair[1]["polygon_m"][0][:2]), pair[1]["polygon_m"][0][2], pair[0]),
        )
        group = []
        for uid, item in ordered:
            glass_index += 1
            group.append(_pane(f"W{glass_index:02d}", uid, item, a, b, ceiling))
        wall_index += 1
        net = fsum(p["area_m2"] for p in group)
        gross = length * space.height_m
        yield dict(
            view=f"E{wall_index:02d}",
            face=i,
            start_m=a,
            end_m=b,
            outward_xy=(axis[1], -axis[0]),
            length_m=length,
            height_m=space.height_m,
            gross_m2=gross,
            glass_m2=net,
            glass_fraction=net / gross,
            panes=group,
        )
    if by_id:
        raise ValueError("Unallocated glass on room " + space.uid)


def measure(model):
    """Left and right follow a view toward the room. Vertical dimensions use room floor zero."""
    assignments = locate(model)
    if not assignments:
        raise ValueError("The model has no measured net glass faces")
    rows = []
    walls = panes = 0
    omitted = []
    for space in sorted(model.spaces, key=lambda s: s.uid):
        if space.uid not in assignments:
            omitted.append(space.uid)
            continue
        footprint = canonical_footprint(space)
        if space.area_m2 is not None and abs(space.area_m2 - footprint.area) > 0.02:
            raise ValueError("Room area differs from measured boundary: " + space.uid)
        # Preserve the raw observation separately. Draw equivalent rings in a stable order.
        floor = space.loops_m[0][0][2]
        loops = [
            [(x, y, floor) for x, y in list(r.coords)[:-1]]
            for r in (footprint.exterior, *footprint.interiors)
        ]
        sides = list(_walls(space, footprint, assignments[space.uid], walls, panes))
        walls += len(sides)
        count = sum(len(w["panes"]) for w in sides)
        panes += count
        rows.append(
            dict(
                plan=f"P{len(rows) + 1:02d}",
                uid=space.uid,
                number=space.number,
                name=space.name,
                loops_m=loops,
                area_m2=footprint.area,
                floor_m=floor,
                height_m=space.height_m,
                net_glass_m2=fsum(w["glass_m2"] for w in sides),
                panes=count,
                walls=sides,
            )
        )
    if panes != len(model.glazing):
        raise ValueError("Every glass face must appear in exactly one elevation")
    return dict(
        schema="bsa.glazing-schedule/1",
        frame=model.frame,
        rooms=rows,
        unmeasured_rooms=omitted,
        walls=walls,
        panes=panes,
        net_glass_m2=fsum(r["net_glass_m2"] for r in rows),
    )
