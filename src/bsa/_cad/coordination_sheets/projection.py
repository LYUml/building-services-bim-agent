"""Project measured allocations and building underlay at a fixed paper scale."""

from math import dist

import shapely as sh
from bsa.sheet_templates.canvas import Frame
from bsa.sheet_templates.views import arrow, dash
from shapely.affinity import affine_transform


def frame(footprints, centre, width, height):
    box = tuple(map(float, sh.total_bounds(list(footprints))))
    x, y, u, v = box
    for scale in (10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 500):
        if (u - x) * 1000 <= scale * width and (v - y) * 1000 <= scale * height:
            return Frame(
                scale, (u + x) * 500 - centre[0] * scale, (v + y) * 500 - centre[1] * scale, tuple(box)
            )
    raise ValueError("Floor outside A3 supported scales")


def paper(f, shape):
    k = 1000 / f.scale
    return affine_transform(shape, (k, 0, 0, k, -f.left / f.scale, -f.bottom / f.scale))


def strokes(sheet, geometry, layer, source, window, *, dashed=False):
    cut = geometry.intersection(window)
    for line in sh.get_parts(cut):
        if line.geom_type not in ("LineString", "LinearRing") or line.length < 0.04:
            continue
        points = list(line.coords)
        if dashed:
            for a, b in zip(points, points[1:]):
                dash(sheet, a, b, layer, source)
        else:
            closed = points[0] == points[-1]
            if not closed or len(points) > 3:
                sheet.path(points[:-1] if closed else points, layer, source, closed=closed)
        yield line


def fabric(sheet, level, window):
    base = min(room.loops_m[0][0][2] for room in level.rooms.values())
    for e in level.geometry.fabric:
        if e.kind == "wall" and e.bottom > base + 1e-5:
            continue
        if e.kind not in ("wall", "door_opening", "window_opening", "column", "stair_zone", "railing"):
            continue
        shape = paper(sheet.frame, e.footprint)
        if not window.intersects(shape):
            continue
        opening = e.kind in ("door_opening", "window_opening")
        layer = "A-DOOR" if opening else "A-WALL"
        yield from strokes(sheet, shape.boundary, layer, e.uid, window, dashed=e.kind == "door_opening")
        if e.kind == "column":
            coords = shape.minimum_rotated_rectangle.exterior.coords
            for a, b in ((0, 2), (1, 3)):
                yield from strokes(sheet, sh.LineString([coords[a], coords[b]]), layer, e.uid, window)


def _device(sheet, element, shape, layer, window):
    key = element.uid
    outline = shape.boundary
    list(strokes(sheet, outline, layer, key, window))
    if not window.contains(shape):
        return
    coords = list(shape.exterior.coords)[:-1]
    if len(coords) != 4:
        return

    def middle(i):
        a, b = coords[i], coords[(i + 1) % 4]
        return tuple((a[k] + b[k]) / 2 for k in (0, 1))

    if element.role == "terminal":
        sheet.line(coords[0], coords[2], layer, key)
        if element.ports[0].service != "return_air":
            sheet.line(coords[1], coords[3], layer, key)
    elif element.role == "equipment":
        u, v = middle(1), middle(3)
        if element.box.kind == "split_indoor":
            inset = shape.buffer(-min(1.0, 0.1 * dist(u, v)), join_style="mitre")
            if not inset.is_empty:
                sheet.path(list(inset.exterior.coords)[:-1], layer, key, closed=True)
        else:
            sheet.circle(
                (shape.centroid.x, shape.centroid.y),
                min(dist(u, v), dist(middle(0), middle(2))) * 0.30,
                layer,
                key,
            )
    elif element.role == "fitting":
        origin = sheet.frame.paper(element.origin_m)
        for p in element.ports:
            sheet.line(origin, sheet.frame.paper(p.origin_m), "M-AXIS", key)


def equipment(sheet, level, window, *, detail):
    oa = level.supply_ids
    for key in sorted(level.elements, key=lambda uid: (uid in oa, uid)):
        e = level.elements[key]
        shape = paper(sheet.frame, level.geometry.allocations[key].footprint)
        if not window.intersects(shape):
            continue
        if e.role != "duct":
            layer = ("M-OA-JOINT" if e.role == "fitting" else "M-OA-BOX") if key in oa else "M-RC-EQPM"
            _device(sheet, e, shape, layer, window)
        else:
            layer = "M-OA-DUCT" if key in oa else "M-RC-RUN"
            list(strokes(sheet, shape.boundary, layer, key, window))
            a, b = map(sheet.frame.paper, e.axis_m)
            if key in oa:
                if not window.covers(sh.LineString((a, b))):
                    raise ValueError("Outdoor air plan clipped a required segment " + key)
                sheet.line(a, b, "M-OA-AXIS", key)
                if detail:
                    radius = e.ports[0].size_m[0] * 500 / sheet.frame.scale
                    bore = sh.LineString([a, b]).buffer(radius, cap_style="flat")
                    if level.outer_m - e.ports[0].size_m[0] > 0.0001:
                        list(strokes(sheet, bore.boundary, "M-OA-IN", key, window, dashed=True))
                if dist(a, b) >= 6:
                    at = lambda t: tuple(v + (w - v) * t for v, w in zip(a, b))
                    arrow(sheet, at(0.42), at(0.56), "M-AIR", key, min(1.8, dist(a, b) * 0.2))
        yield key, shape


def opening(sheet, level, item, window):
    a, b = map(sheet.frame.paper, (item["entry_m"], item["exit_m"]))
    width = item["reserved_width_m"] * 500 / sheet.frame.scale
    rect = sh.LineString([a, b]).buffer(width, cap_style="flat")
    list(strokes(sheet, rect.boundary, "M-CUT", item["wall_part"], window, dashed=True))
    return rect
