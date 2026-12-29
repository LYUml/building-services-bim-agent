"""Paper symbols and duct projections common to plan and enlarged views."""

from math import dist

from shapely.geometry import LineString, Point, Polygon

from ..readback.envelopes import corners
from ..readback.primitives import straight
from ..readback.sections import cross, dot
from .schedule import AIR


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


def marker(sheet, row, item, obstacles):
    """Draw the declared envelope at scale beside the standard location symbol."""
    p = sheet.frame.paper(row["origin_m"])
    colour = "BSA-ALERT" if row.get("status") == "fail" else "M-NODE"
    outline = None
    if item.box:
        pts = [sheet.frame.paper(v) for v in corners(item)]
        sheet.path(pts, "M-SEGMENT", item.uid, closed=True)
        outline = Polygon(pts)
        obstacles.append(outline)
    if item.box and sheet.frame.scale >= 75:
        if item.role == "terminal":
            sheet.line(pts[0], pts[2], colour, item.uid)
            sheet.line(pts[1], pts[3], colour, item.uid)
        else:
            radius = min(1.8, min(item.box.size_m[:2]) * 320 / sheet.frame.scale)
            x, y = p
            sheet.path(
                [(x - radius, y), (x, y + radius), (x + radius, y), (x, y - radius)],
                colour,
                item.uid,
                closed=True,
            )
            sheet.circle(p, radius * 0.30, colour, item.uid)
    else:
        symbol(sheet, p, item.role == "terminal", item.uid, colour)
        obstacles.append(Point(p).buffer(3.1))
    return row, p, colour, outline


def _size(shape, size):
    return ("D" if shape == "round" else "") + " x ".join(f"{s * 1000:.1f}".removesuffix(".0") for s in size)


def draw_run(sheet, item, obstacles, issues, labels=None, entries=None):
    """Draw a projected axis once and return its paper trace and half-width."""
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
    if entries is not None:
        entries.append(row)
    if len(pts) < 2:
        if pts:
            sheet.circle(pts[0], 1.4, "M-SEGMENT", item.uid)
            obstacles.append(Point(pts[0]).buffer(1.4))
        issues.append(dict(uid=item.uid, reason="vertical_or_missing_axis"))
        return (Point(pts[0]), 1.4) if pts else None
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
            if labels is not None and len(sizes) == 1 and item.ports[0].size_m and line.length >= 20:
                row["section_mm"] = _size(*next(iter(sizes)))
                labels.append((item.uid, line, callout(row["section_mm"]), 0.35))
        obstacles.append(line.buffer(0.32))
        return line, 0.32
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
    if labels is not None and length >= 18:
        labels.append((item.uid, line, callout(_size(spec.shape, spec.size)), radius))
    return line, radius


def draw_connections(sheet, item, obstacles):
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
        elif item.role == "equipment" and not item.box:
            segment = LineString([centre, position])
            if segment.length > 3.1:
                start = tuple(segment.interpolate(3.0).coords[0])
                sheet.line(start, position, "M-SEGMENT", item.uid)
                obstacles.append(segment.buffer(0.45))
