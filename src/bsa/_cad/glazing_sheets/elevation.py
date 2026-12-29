"""Projected clear-glass elevations from measured wall stations and room-floor datum."""

from ..sheet_templates.canvas import text_width
from ..sheet_templates.views import arrow, dash, rect, strip
from .common import fit, label, mm, table
from .plan import room_shape


def _key_plan(book, view, sheet):
    wall, room = view.wall, view.room
    target = book.plan_for_wall[wall["view"]]
    strip(sheet, 290, "KEY PLAN    /    " + book.number(target) + "    /    NTS", [])
    x0, y0, x1, y1 = room_shape(room).bounds
    factor = min(50 / (x1 - x0), 29 / (y1 - y0))

    def key(p):
        return 375 + factor * (p[0] - (x0 + x1) / 2), 258 + factor * (p[1] - (y0 + y1) / 2)

    for loop in room["loops_m"]:
        sheet.path([key(p) for p in loop], "A-PROJ", room["uid"], closed=True)
    a, b = key(wall["start_m"]), key(wall["end_m"])
    dx, dy = wall["outward_xy"]
    x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    sheet.line(a, b, "A-KEY", wall["view"])
    arrow(sheet, (x + dx * 7, y + dy * 7), (x + dx * 1.2, y + dy * 1.2), "A-KEY", wall["view"])
    return book.jump(view, target, (338, 235, 412, 289))


def _chain(sheet, values, origin, *, horizontal, source):
    def point(s):
        return (s, origin) if horizontal else (origin, s)

    stations = sorted(values)
    for start, end in zip(stations, stations[1:]):
        length = end - start
        if length >= text_width(mm(length * sheet.frame.scale / 1000), 2.35) + 4:
            sheet.dim(point(start), point(end), -11, source=source)


def _panel(sheet, pane, selected):
    xa = pane["left_m"]
    a, b = sheet.frame.paper((xa, pane["sill_m"]))
    c, d = sheet.frame.paper((xa + pane["width_m"], pane["head_m"]))
    uid = pane["uid"]
    rect(sheet, a, b, c, d, "A-GLAZ" if selected else "A-PROJ", uid)
    w, h = c - a, d - b
    if selected and min(w, h) >= 19:
        for start, end in ((2.3, 7.6), (2.5, 4.8)):
            sheet.line((a + start, d - end), (a + end, d - start), "A-SYMB", uid)
    if selected and h > 6 and w > text_width(pane["mark"], 2.8, True) + 3:
        sheet.text(
            (a + c) / 2, (b + d) / 2 - 1.05, pane["mark"], 2.8, "A-NOTE", uid, bold=True, align="center"
        )
    return a, b, c, d


def _project(sheet, view):
    wall = view.wall
    length, height = wall["length_m"], wall["height_m"]
    x0, y0 = sheet.frame.paper((0, 0))
    x1, y1 = sheet.frame.paper((length, height))
    uid = view.room["uid"]
    rect(sheet, x0, y0, x1, y1, "A-WALL", uid)
    if x1 - x0 > 23:
        sheet.dim((x0, y1), (x1, y1), 12, source=uid)
    if y1 - y0 > 23:
        sheet.dim((x0, y0), (x0, y1), 12, source=uid)
    xs, ys = {x0, x1}, {y0, y1}
    for pane in wall["panes"]:
        selected = pane in view.rows
        a, b, c, d = _panel(sheet, pane, selected)
        if selected:
            xs.update((a, c))
            ys.update((b, d))
        if len(wall["panes"]) == 1:
            for x in (a, c):
                dash(sheet, (x, b), (x, y0), "A-SYMB", pane["uid"])
            for y in (b, d):
                dash(sheet, (c, y), (x1, y), "A-SYMB", pane["uid"])
    _chain(sheet, xs, y0, horizontal=True, source=wall["view"])
    _chain(sheet, ys, x1, horizontal=False, source=wall["view"])
    # Level symbol stays clear of both dimension strings.
    x = x0 - 26
    sheet.line((x - 6, y0), (x0 - 17, y0), "A-PROJ", uid)
    sheet.path(((x - 2.5, y0 + 4), (x, y0), (x + 2.5, y0 + 4), (x - 2.5, y0 + 4)), "A-NOTE", uid)
    sheet.text(x, y0 + 6, "0.000", 2.15, "A-NOTE", uid, align="center")


def _schedule(sheet, view):
    rows = []
    for p in view.rows:
        sizes = [mm(p[k + "_m"]) for k in ("left", "width", "right", "sill", "height", "head", "above")]
        rows.append(
            (p["uid"], [p["mark"], label(p["uid"], "SEE CSV", 56, 2.25), *sizes, f"{p['area_m2']:.3f}"])
        )
    table(
        sheet,
        "NET GLASS     /     OFFSETS FROM WALL ENDS     /     VERTICAL DIMENSIONS FROM ROOM FLOOR",
        (23, 60, 31, 31, 31, 31, 31, 31, 31, 30),
        ("MARK", "MODEL ID", "LEFT", "WIDTH", "RIGHT", "SILL", "HEIGHT", "HEAD", "ABOVE", "NET m2"),
        rows,
    )


def draw(book, view):
    wall, room = view.wall, view.room
    frame = fit((0, 0, wall["length_m"], wall["height_m"]), centre=(172, 182), width=248, height=138)
    sheet = book.start(view, frame)
    links = [_key_plan(book, view, sheet)]
    _project(sheet, view)
    _schedule(sheet, view)
    strip(
        sheet,
        235,
        "WALL    /    " + wall["view"],
        [
            "Floor datum   0.000 m",
            f"Project floor Z   {room['floor_m']:.3f} m",
            f"Gross wall   {wall['gross_m2']:.3f} m2",
            f"Net glass   {wall['glass_m2']:.3f} m2",
            f"Glass / wall   {wall['glass_fraction'] * 100:.2f} %",
        ],
        source=room["uid"],
    )
    strip(
        sheet,
        195,
        "EXTENTS",
        [
            "Offsets are to the clear glass.",
            "See schedule for close spacings.",
            "Check structural openings on site.",
        ],
    )
    return book.finish(view, sheet, "VIEW TOWARD ROOM   /   FRAME EXCLUDED", links)
