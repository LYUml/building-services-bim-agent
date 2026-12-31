"""Plan view of measured boundaries, paths and point symbols. No inferred fittings."""

from shapely.geometry import LineString, Polygon, box

from ..room_label import polylabel
from ..sheet_templates import printable
from .interfaces import draw_markers
from .symbols import draw_connections, draw_run, marker


def _rooms(sheet, model, obstacles, issues):
    labels = []
    for room in sorted(model.spaces, key=lambda r: r.uid):
        if not room.loops_m:
            issues.append(dict(uid=room.uid, reason="missing_footprint"))
            continue
        loops = [[sheet.frame.paper(p) for p in ring] for ring in room.loops_m]
        loops.sort(key=lambda ring: Polygon(ring).area, reverse=True)
        shape = Polygon(loops[0], loops[1:])
        if not shape.is_valid or shape.area <= 0:
            raise ValueError("Invalid room plan footprint: " + room.uid)
        if (
            room.area_m2 is not None
            and abs(shape.area * (sheet.frame.scale / 1000) ** 2 - room.area_m2) > 0.02
        ):
            issues.append(dict(uid=room.uid, reason="area_mismatch"))
        for i, loop in enumerate(loops):
            sheet.path(loop, "A-VOID" if i else "A-ROOM", room.uid, closed=True)
        obstacles.append(shape.boundary)
        if room.number:
            label = "R " + room.number
            if not printable(label) or len(label) > 12:
                issues.append(dict(uid=room.uid, reason="room_label_in_schedule_only"))
                continue
            anchor = polylabel(shape, tolerance=0.2)
            labels.append((room.uid, (anchor.x, anchor.y), label, room.name, shape))
    return labels


def _dimension(sheet, obstacles):
    """Reserve the printed dimension chain before placing tags and their leaders."""
    x0, y0, x1, y1 = sheet.frame.bounds
    left, bottom = sheet.frame.paper((x0, y0))
    right, top = sheet.frame.paper((x1, y1))
    # The chain projects 1.4 mm past each end. Its text baseline sits
    # 1.35 mm above the line and the caps are 2.35 mm high.
    if right - left >= 26:
        sheet.dim((left, top), (right, top), 10)
        obstacles.append(box(left - 2, top + 8.5, right + 2, top + 14.5))
        for x in (left, right):
            obstacles.append(LineString([(x, top + 0.8), (x, top + 11.5)]).buffer(0.3))
    if top - bottom >= 26:
        sheet.dim((left, bottom), (left, top), 10)
        obstacles.append(box(left - 14.5, bottom - 2, left - 8.5, top + 2))
        for y in (bottom, top):
            obstacles.append(LineString([(left - 0.8, y), (left - 11.5, y)]).buffer(0.3))


def draw(sheet, model, schedule):
    obstacles, issues, entries, sections = [], [], [], []
    if model.architecture:
        from . import cut

        schedule["architectural_cut"] = cut.draw(sheet, model, obstacles)
    rooms = _rooms(sheet, model, obstacles, issues)
    if model.glazing:
        from ..glass_marks import spans
        from ..readback.glazing import locate

        schedule["net_glazing"] = locate(model)
        spans(
            sheet,
            ((uid, g["polygon_m"]) for panes in schedule["net_glazing"].values() for uid, g in panes.items()),
            obstacles=obstacles,
        )
    if "floor" in schedule:
        from .architecture import draw_floor

        draw_floor(sheet, schedule, obstacles, issues)
    _dimension(sheet, obstacles)
    for item in sorted(model.elements, key=lambda e: e.uid):
        if item.role in ("duct", "flex_duct"):
            draw_run(sheet, item, obstacles, issues, sections, entries)
        elif item.role in ("fitting", "accessory", "equipment"):
            draw_connections(sheet, item, obstacles)
    owners = {e.uid: e for e in model.elements}
    markers = []
    for key in ("terminals", "equipment"):
        for row in schedule[key]:
            if not row["origin_m"]:
                issues.append(dict(uid=row["uid"], reason="missing_symbol_location"))
                continue
            markers.append(marker(sheet, row, owners[row["uid"]], obstacles))
    draw_markers(sheet, schedule["interfaces"], obstacles, issues)
    if schedule.get("room_circuits"):
        # Each equipment and terminal number is keyed to its own enlarged view.
        markers = []
        obstacles.append(box(231, 96, 327, 272))
    schedule.update(issues=issues, runs=entries)
    return dict(obstacles=obstacles, markers=markers, sections=sections, rooms=rooms)
