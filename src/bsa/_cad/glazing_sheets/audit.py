"""Recover world-space glass corners from the actual 2D DXF elevation."""

from math import dist, fsum, isclose


def inspect(view, doc):
    """Only the scheduled panes belong on A-GLAZ. Context and symbols use separate layers."""
    if doc.units != 4:
        raise ValueError("Expected an elevation in millimetres")
    wall = view.wall
    origin = wall["start_m"]
    dx, dy = ((b - a) / wall["length_m"] for a, b in zip(origin[:2], wall["end_m"][:2], strict=True))
    records = []
    for entity, pane in zip(doc.modelspace().query('*[layer=="A-GLAZ"]'), view.rows, strict=True):
        if entity.dxftype() != "LWPOLYLINE" or not entity.closed or entity.has_arc or len(entity) != 4:
            raise ValueError("Expected a closed rectangular elevation outline for " + pane["mark"])
        world = []
        for x, y, z in entity.vertices_in_wcs():
            if abs(z) > 1e-6:
                raise ValueError("Non-planar glass outline in plotted elevation")
            world.append((origin[0] + x * dx / 1000, origin[1] + x * dy / 1000, origin[2] + y / 1000))
        error = max(dist(p, q) for p, q in zip(world, pane["polygon_m"], strict=True))
        area = dist(world[0], world[1]) * dist(world[1], world[2])
        if error > 1e-7 or not isclose(area, pane["area_m2"], rel_tol=1e-9, abs_tol=1e-8):
            raise ValueError("Saved elevation differs from model glass " + pane["uid"])
        records.append(dict(uid=pane["uid"], mark=pane["mark"], net_m2=area, max_corner_error_m=error))
    return dict(panes=records, net_m2=fsum(p["net_m2"] for p in records))
