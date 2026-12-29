"""Plan view of measured boundaries, paths and point symbols. No inferred fittings."""

from shapely.geometry import Polygon

from ..room_label import polylabel
from ..sheet_templates import printable
from .interfaces import draw_markers
from .labels import Labels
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


def _dimension(sheet):
    x0, y0, x1, y1 = sheet.frame.bounds
    a, b = sheet.frame.paper((x0, y0)), sheet.frame.paper((x1, y1))
    if b[0] - a[0] >= 26:
        sheet.dim((a[0], b[1]), b, 10)
    if b[1] - a[1] >= 26:
        sheet.dim(a, (a[0], b[1]), 10)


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
    _dimension(sheet)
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
        from shapely.geometry import box

        obstacles.append(box(231, 96, 327, 272))
    labels = Labels(sheet, obstacles)
    for row, p, colour, outline in markers:
        labels.place(row["uid"], p, row["ref"], layer=colour, priority=True, outline=outline)
    for uid, line, label, radius in sections:
        first = label.splitlines()[0]
        for value in dict.fromkeys(
            [label, label.replace("  ", "\n", 1), first, first.replace("  ", "\n", 1)]
        ):
            if _section_label(labels, uid, line, value, radius):
                break
        else:
            labels.gaps.append(dict(uid=uid, label=label, reason="no_clear_label_position"))
    for uid, p, label, name, shape in rooms:
        if schedule.get("room_circuits"):
            labels.place(uid, p, label.removeprefix("R "), layer="BSA-INK", h=2.30, priority=True, room=shape)
            continue
        if name and printable(name) and len(name) <= 36:
            if labels.place(uid, p, label + "\n" + name.upper(), layer="A-TAG", h=2.05, room=shape):
                continue
            labels.gaps.pop()
        labels.place(uid, p, label, layer="A-TAG", h=2.15, room=shape)
    return dict(labels=labels.placed, issues=issues + labels.gaps, runs=entries)


def _section_label(labels, uid, line, label, radius):
    for ratio in (0.5, 0.35, 0.65, 0.2, 0.8, 0.1, 0.9):
        p = tuple(line.interpolate(ratio, normalized=True).coords[0])
        if labels.place(uid, p, label, layer="M-DIM", h=2.05, offset=radius):
            return True
        labels.gaps.pop()
    return False
