"""Plan view of measured boundaries, paths and point symbols. No inferred fittings."""

from math import dist

from shapely.geometry import LineString, Point, Polygon

from ..readback.primitives import straight
from ..readback.sections import cross, dot
from ..room_label import polylabel
from ..sheet_templates import printable
from .interfaces import draw_markers
from .labels import Labels
from .schedule import AIR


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


def symbol(sheet, p, terminal, uid=None, layer="M-NODE"):
    x, y = p
    if terminal:
        a, b, c, d = (x - 2.2, y - 2.2), (x + 2.2, y - 2.2), (x + 2.2, y + 2.2), (x - 2.2, y + 2.2)
        sheet.path((a, b, c, d), layer, uid, closed=True)
        sheet.line(a, c, layer, uid)
        sheet.line(b, d, layer, uid)
    else:
        sheet.path([(x - 3, y), (x, y + 3), (x + 3, y), (x, y - 3)], layer, uid, closed=True)
        sheet.circle(p, 0.9, layer, uid)


def _size(shape, size):
    return ("D" if shape == "round" else "") + " x ".join(f"{s * 1000:.1f}".removesuffix(".0") for s in size)


def _run(sheet, item, obstacles, issues, labels, entries):
    pts = []
    for v in item.axis_m:
        p = sheet.frame.paper(v)
        if not pts or dist(pts[-1], p) > 1e-5:
            pts.append(p)
    spec = straight(item)
    row = dict(
        uid=item.uid,
        mark=item.mark,
        role=item.role,
        axis_m=item.axis_m,
        length_m=item.length_m,
        section_mm=_size(spec.shape, spec.size) if spec else None,
        centreline_z_m=None,
    )
    if len(item.axis_m) >= 2:
        levels = [p[2] for p in item.axis_m]
        if max(levels) - min(levels) < 1e-6:
            row["centreline_z_m"] = levels[0]
    entries.append(row)
    if len(pts) < 2:
        if pts:
            sheet.circle(pts[0], 1.4, "M-SEGMENT", item.uid)
            obstacles.append(Point(pts[0]).buffer(1.4))
        issues.append(dict(uid=item.uid, reason="vertical_or_missing_axis"))
        return
    service = {p.service for p in item.ports}
    code = (
        {"supply_air": "SAD", "return_air": "RAD", "exhaust_air": "EAD"}.get(next(iter(service)))
        if len(service) == 1
        else None
    )
    layer = "M-" + code if code else "M-SEGMENT"
    row["service"] = code

    def callout(section):
        title = (code + "  " if code else "") + section
        level = row["centreline_z_m"]
        return title if level is None else f"{title}\nCL Z {level:.3f} m"

    if item.role == "flex_duct":
        layer = "M-FLEX"
    line = LineString(pts)
    if not spec:
        sheet.path(pts, layer, item.uid)
        if item.role != "flex_duct":
            issues.append(dict(uid=item.uid, reason="centreline_only"))
            # Some inspections record a square section but omit its roll.
            sizes = {(p.shape, p.size_m) for p in item.ports}
            if len(sizes) == 1 and item.ports[0].size_m and line.length >= 20:
                row["section_mm"] = _size(*next(iter(sizes)))
                labels.append((item.uid, line, callout(row["section_mm"]), 0.35))
        obstacles.append(line.buffer(0.32))
        return
    a, b = pts
    length = dist(a, b)
    n = (-(b[1] - a[1]) / length, (b[0] - a[0]) / length, 0.0)
    width = (
        spec.size[0]
        if spec.shape == "round"
        else (
            spec.size[0] * abs(dot(n, spec.width)) + spec.size[1] * abs(dot(n, cross(spec.axis, spec.width)))
        )
    )
    radius = width * 500 / sheet.frame.scale
    sheet.line(a, b, "M-AXIS", item.uid)
    for sign in (-1, 1):
        x, y = sign * n[0] * radius, sign * n[1] * radius
        sheet.line((a[0] + x, a[1] + y), (b[0] + x, b[1] + y), layer, item.uid)
    obstacles.append(line.buffer(radius + 0.16, cap_style="flat"))
    if length >= 18:
        labels.append((item.uid, line, callout(_size(spec.shape, spec.size)), radius))


def _connection_symbols(sheet, item, obstacles):
    """Lines between observed interfaces are schematic and never used for lengths."""
    ports = [p for p in item.ports if p.service in AIR and p.origin_m]
    centre = sheet.frame.paper(item.origin_m) if item.origin_m else None
    for port in ports:
        position = sheet.frame.paper(port.origin_m)
        sheet.circle(position, 0.50, "M-SEGMENT", item.uid)
        obstacles.append(Point(position).buffer(0.58))
        if not centre or dist(centre, position) < 0.1:
            continue
        if item.role == "fitting" and item.fitting in (
            "tee",
            "tap",
            "union",
            "transition",
            "elbow",
            "wye",
            "cross",
        ):
            sheet.line(centre, position, "M-SEGMENT", item.uid)
            obstacles.append(LineString([centre, position]).buffer(0.45))
        elif item.role == "equipment":
            segment = LineString([centre, position])
            if segment.length > 3.1:
                start = tuple(segment.interpolate(3.0).coords[0])
                sheet.line(start, position, "M-SEGMENT", item.uid)
                obstacles.append(segment.buffer(0.45))


def draw(sheet, model, schedule):
    obstacles, issues, entries, sections = [], [], [], []
    rooms = _rooms(sheet, model, obstacles, issues)
    if "floor" in schedule:
        from .architecture import draw_floor

        draw_floor(sheet, schedule, obstacles, issues)
    _dimension(sheet)
    for item in sorted(model.elements, key=lambda e: e.uid):
        if item.role in ("duct", "flex_duct"):
            _run(sheet, item, obstacles, issues, sections, entries)
        elif item.role in ("fitting", "accessory", "equipment"):
            _connection_symbols(sheet, item, obstacles)
    markers = []
    for key in ("terminals", "equipment"):
        for row in schedule[key]:
            if not row["origin_m"]:
                issues.append(dict(uid=row["uid"], reason="missing_symbol_location"))
                continue
            p = sheet.frame.paper(row["origin_m"])
            colour = "BSA-ALERT" if row.get("status") == "fail" else "M-NODE"
            symbol(sheet, p, key == "terminals", row["uid"], colour)
            obstacles.append(Point(p).buffer(3.1))
            markers.append((row, p, colour))
    draw_markers(sheet, schedule["interfaces"], obstacles, issues)
    labels = Labels(sheet, obstacles)
    for row, p, colour in markers:
        labels.place(row["uid"], p, row["ref"], layer=colour, priority=True)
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
