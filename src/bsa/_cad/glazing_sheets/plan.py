"""Measured room key plan, view arrows and linked wall index."""

from shapely.geometry import LineString, Point, box

from ..glass_marks import spans
from ..room_label import polylabel
from ..sheet_templates.views import arrow, strip
from .common import fit, label, mm, table


def room_shape(room):
    from shapely.geometry import Polygon

    rings = sorted(
        ([p[:2] for p in loop] for loop in room["loops_m"]), key=lambda loop: Polygon(loop).area, reverse=True
    )
    return Polygon(rings[0], rings[1:])


def outline(sheet, room):
    for loop in room["loops_m"]:
        sheet.path([sheet.frame.paper(p) for p in loop], "A-WALL", room["uid"], closed=True)
    spans(sheet, ((p["uid"], p["polygon_m"]) for w in room["walls"] for p in w["panes"]))


def _key(sheet, room, shape):
    anchor = polylabel(shape, tolerance=0.005)
    x, y = sheet.frame.paper((anchor.x, anchor.y))
    free = anchor.distance(shape.boundary) * 1000 / sheet.frame.scale
    name = label((room.get("name") or "").upper(), room["plan"], min(84, 1.65 * free), 3.5)
    if free > 17:
        sheet.text(x, y + 4, name, 3.5, "A-NOTE", room["uid"], bold=True, align="center")
        sheet.text(
            x, y - 3, f"{room['area_m2']:.2f} m2", 2.65, source=room["uid"], align="center", calculated=True
        )
        sheet.text(x, y - 9, "HEIGHT  " + mm(room["height_m"]), 2.25, source=room["uid"], align="center")
        from ..sheet_templates.canvas import text_width

        half = max(19, text_width(name, 3.5, True) / 2 + 1)
        return box(x - half, y - 11, x + half, y + 10)
    return None


def _tags(sheet, walls, blocked):
    """Place the pane ID inside the room. The elevation remains authoritative for stacked panes."""
    from ..sheet_templates.canvas import text_width

    labels = []
    for wall in walls:
        dx, dy = wall["outward_xy"]
        for pane in wall["panes"]:
            a, b = map(sheet.frame.paper, pane["polygon_m"][:2])
            x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            size = mm(pane["width_m"]) + " x " + mm(pane["height_m"])
            sill = "SILL  " + mm(pane["sill_m"])
            width = max(text_width(size, 2.1), text_width(sill, 2.1), text_width(pane["mark"], 2.6, True))
            offset = 5 + abs(dx) * (width / 2) + abs(dy) * 7
            u, v = x - dx * offset, y - dy * offset
            region = box(u - width / 2 - 1, v - 8.1, u + width / 2 + 1, v + 7.7)
            if any(region.intersects(other) for other in blocked):
                continue
            blocked.append(region)
            uid = pane["uid"]
            sheet.text(u, v + 3.5, pane["mark"], 2.6, "A-TAG", uid, bold=True, align="center")
            sheet.text(u, v - 1.4, size, 2.1, "A-NOTE", uid, align="center")
            sheet.text(u, v - 5.8, sill, 2.1, "A-NOTE", uid, align="center")
            labels.append((pane["mark"], region.bounds))
    return labels


def _marker(sheet, wall, blocked):
    a = sheet.frame.paper(wall["start_m"])
    b = sheet.frame.paper(wall["end_m"])
    dx, dy = wall["outward_xy"]
    for fraction in (0.5, 0.34, 0.66, 0.2, 0.8):
        base = tuple(u + (v - u) * fraction for u, v in zip(a, b, strict=True))
        x, y = base
        centre = x + dx * 12, y + dy * 12
        tail = (x + dx * 7.3, y + dy * 7.3)
        head = (x + dx * 2, y + dy * 2)
        icon = Point(centre).buffer(5.3).union(LineString((tail, head)).buffer(1.4))
        if any(icon.intersects(other) for other in blocked):
            continue
        blocked.append(icon)
        sheet.circle(centre, 4.6, "A-NOTE", wall["view"])
        sheet.fit_text(
            centre[0],
            centre[1] - 1,
            wall["view"],
            7.7,
            2.25,
            layer="A-NOTE",
            source=wall["view"],
            bold=True,
            align="center",
        )
        arrow(sheet, tail, head, "A-NOTE", wall["view"])
        return (centre[0] - 5, centre[1] - 5, centre[0] + 5, centre[1] + 5)
    return None


def _index(book, view, sheet, links):
    widths = (22, 39, 48, 48, 31, 27, 22, 33, 32, 28)
    labels = (
        "VIEW",
        "SHEET",
        "LEFT X / Y   (m)",
        "RIGHT X / Y   (m)",
        "LENGTH",
        "HEIGHT",
        "PANES",
        "WALL m2",
        "GLASS m2",
        "GLASS %",
    )

    def xy(p):
        return f"{p[0]:.3f} / {p[1]:.3f}"

    rows = []
    for w in view.rows:
        key = w["view"]
        rows.append(
            (
                key,
                [
                    key,
                    book.number(key),
                    xy(w["start_m"]),
                    xy(w["end_m"]),
                    mm(w["length_m"]),
                    mm(w["height_m"]),
                    str(len(w["panes"])),
                    f"{w['gross_m2']:.3f}",
                    f"{w['glass_m2']:.3f}",
                    f"{100 * w['glass_fraction']:.2f}",
                ],
            )
        )
    y = table(
        sheet, "WALL INDEX     /     VIEW TOWARD ROOM     /     PROJECT COORDINATES", widths, labels, rows
    )
    for i, w in enumerate(view.rows):
        links.append(book.jump(view, w["view"], (7.3, y - 10 * i - 9.7, 67.7, y - 10 * i - 0.3)))


def draw(book, view):
    room = view.room
    shape = room_shape(room)
    frame = fit(shape.bounds, width=247, height=140, centre=(172, 183))
    sheet = book.start(view, frame, north=True)
    links = []
    outline(sheet, room)
    key = _key(sheet, room, shape)
    x0, y0, x1, y1 = shape.bounds
    a, b = frame.paper((x0, y0)), frame.paper((x1, y1))
    if b[0] - a[0] > 24:
        sheet.dim((a[0], b[1]), b, 21, source=room["uid"])
    if b[1] - a[1] > 24:
        sheet.dim(a, (a[0], b[1]), 21, source=room["uid"])
    blocked = [LineString([frame.paper(p) for p in (*loop, loop[0])]) for loop in room["loops_m"]]
    blocked.append(box(9, 262, 35, 289))
    if key is not None:
        blocked.append(key)
    links.extend(
        book.jump(view, book.sheet_for_mark[k], area) for k, area in _tags(sheet, view.rows, blocked)
    )
    omitted = []
    for wall in view.rows:
        area = _marker(sheet, wall, blocked)
        if area:
            links.append(book.jump(view, wall["view"], area))
        else:
            omitted.append(wall["view"])
    _index(book, view, sheet, links)
    name = label(room["uid"], room["plan"] + "   /   SEE CSV", 67)
    strip(
        sheet,
        290,
        "ROOM REFERENCE",
        [
            "Room   " + name,
            "Floor Z   " + f"{room['floor_m']:.3f} m",
            f"Floor area   {room['area_m2']:.3f} m2",
            f"Clear height   {mm(room['height_m'])} mm",
            f"Net glass   {room['net_glass_m2']:.3f} m2   /   {room['panes']} panes",
        ],
        source=room["uid"],
    )
    strip(
        sheet,
        249,
        "READING THE PLAN",
        [
            "Paired ticks mark net glass extents.",
            "Glass at every height is projected.",
            "Arrows look toward the room.",
            "Table endpoints run left to right.",
            "Overall dimensions follow X and Y.",
        ],
    )
    summary = "Table only   " + ", ".join(omitted) if omitted else "See wall index for elevation sheets."
    notes = [
        summary,
        "Verify frame sizes and site levels.",
        "Sizes show clear width x height.",
        "Check wall build-up separately.",
    ]
    if book.analysis:
        notes.append("Daylight plan   " + book.number("D01"))
        links.append(book.jump(view, "D01", (338, 174, 412, 185)))
    strip(sheet, 208, "COORDINATION", notes)
    return book.finish(view, sheet, "ROOM BOUNDARY AND NET GLASS EXTENTS", links)
