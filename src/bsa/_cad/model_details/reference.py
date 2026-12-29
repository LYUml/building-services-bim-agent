"""Crop observed room edges without creating walls along the edge of a detail."""

from shapely.geometry import LineString, Polygon, box

from ..model_plan.architecture import symbol
from ..room_label import polylabel
from ..sheet_templates import printable

CROP = (35, 98, 324, 269)


def _segments(geometry):
    if geometry.is_empty:
        return
    if geometry.geom_type == "LineString":
        yield geometry
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from _segments(part)


def _label(room, shape):
    if not room.number or not printable(room.number):
        return
    parts = (
        [shape]
        if shape.geom_type == "Polygon"
        else [g for g in getattr(shape, "geoms", ()) if g.geom_type == "Polygon"]
    )
    visible = max(parts, key=lambda p: p.area, default=None)
    if visible is None or visible.area < 120:
        return
    point = polylabel(visible, tolerance=0.2)
    label = "R " + room.number
    if room.name and printable(room.name) and len(room.name) <= 36:
        label += "\n" + room.name.upper()
    return (room.uid, (point.x, point.y), label, visible)


def floor(sheet, model, schedule, obstacles):
    crop = box(*CROP)
    if model.architecture:
        from ..model_plan import cut

        cut.draw(sheet, model, obstacles, region=CROP)
    labels = []
    for room in sorted(model.spaces, key=lambda r: r.uid):
        if not room.loops_m:
            continue
        loops = [[sheet.frame.paper(p) for p in loop] for loop in room.loops_m]
        loops.sort(key=lambda loop: Polygon(loop).area, reverse=True)
        shape = Polygon(loops[0], loops[1:])
        if not shape.intersects(crop):
            continue
        for i, ring in enumerate([shape.exterior, *shape.interiors]):
            # Intersect the linework, not the polygon. A crop edge is not a model wall.
            for segment in _segments(LineString(ring).intersection(crop)):
                pts = list(segment.coords)
                if segment.length < 1e-4:
                    continue
                layer = "A-VOID" if i else "A-ROOM"
                if segment.is_ring:
                    sheet.path(pts[:-1], layer, room.uid, closed=True)
                else:
                    sheet.path(pts, layer, room.uid)
                obstacles.append(segment)
        tag = _label(room, shape.intersection(crop))
        if tag:
            labels.append(tag)
    for item in schedule.get("floor", {}).get("openings", []):
        p = sheet.frame.paper(item["origin_m"])
        axis = item["axis"]
        width = item["width_m"] * 1000 / sheet.frame.scale
        line = LineString([(p[0] + d * axis[0], p[1] + d * axis[1]) for d in (-width / 2, width / 2)])
        if crop.contains(line.buffer(1)) and width >= 1:
            symbol(sheet, p, axis, width, item["kind"], item["uid"])
            obstacles.append(line.buffer(1))
    return labels


def _ticks(sheet):
    x0, y0, x1, y1 = CROP
    for x, dx in ((x0, 1), (x1, -1)):
        for y, dy in ((y0, 1), (y1, -1)):
            sheet.line((x, y), (x + dx * 4, y))
            sheet.line((x, y), (x, y + dy * 4))


def dimensions(sheet, terminals):
    """Witness lines show projected centre spacing only. Record the source points for each interval."""
    _ticks(sheet)
    result = []
    for axis in (0, 1):
        pairs = sorted((t["origin_m"][axis], t["ref"]) for t in terminals if t["origin_m"])
        stations = []
        for value, ref in pairs:
            if stations and value - stations[-1][0] < 1e-6:
                stations[-1][1].append(ref)
            else:
                stations.append((value, [ref]))
        for (u, a), (v, b) in zip(stations, stations[1:]):
            start, end = (sheet.frame.paper((x, x))[axis] for x in (u, v))
            if end - start < 25:
                continue

            def witness(t):
                return (CROP[0] - 1, t) if axis else (t, CROP[3] + 1)

            entity = sheet.dim(witness(start), witness(end), 10)
            result.append(dict(entity=entity, from_refs=a, to_refs=b, axis="XY"[axis], distance_m=v - u))
    return result
