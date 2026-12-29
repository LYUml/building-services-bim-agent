"""Actual Radiance workplane positions and a separate steady airflow path schedule."""

from shapely.geometry import LineString, Point, box

from ..sheet_templates.canvas import text_width
from ..sheet_templates.views import arrow, strip
from .common import fit, label, mm, table
from .plan import outline, room_shape


def _grid(sheet, room, observations, digest):
    shape = room_shape(room)
    frame = sheet.frame
    points = [frame.paper((p["x_m"], p["y_m"])) for p in observations]
    blocked = [LineString([frame.paper(p) for p in (*loop, loop[0])]) for loop in room["loops_m"]]
    spots = [Point(p).buffer(1.6) for p in points]
    hidden = 0
    for k, ((x, y), row) in enumerate(zip(points, observations, strict=True)):
        source = digest + "#" + row["sensor"]
        sheet.line((x - 1.4, y), (x + 1.4, y), "E-SENS", source)
        sheet.line((x, y - 1.4), (x, y + 1.4), "E-SENS", source)
        value = f"{row['illuminance_lux']:.1f}"
        radius = max(text_width(value, 2.65, True), text_width(row["sensor"], 2.05)) / 2 + 1.2
        bounds = box(x - radius, y - 7.5, x + radius, y + 6)
        if (
            not shape.contains(Point(row["x_m"], row["y_m"]))
            or any(bounds.intersects(b) for b in blocked)
            or any(i != k and bounds.intersects(p) for i, p in enumerate(spots))
        ):
            hidden += 1
            continue
        blocked.append(bounds)
        sheet.text(x, y + 2.8, row["sensor"], 2.05, "E-SENS", source, align="center")
        sheet.text(x, y - 5.7, value, 2.65, "E-DATA", source, bold=True, calculated=True, align="center")
    return blocked + spots, hidden


def _flow(sheet, room, rows, blocked):
    links = []
    for wall in room["walls"]:
        dx, dy = wall["outward_xy"]
        for pane in wall["panes"]:
            item = next((p for p in rows if p["uid"] == pane["uid"]), None)
            if item is None:
                continue
            a, b = map(sheet.frame.paper, pane["polygon_m"][:2])
            x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            cx, cy = x + dx * 18, y + dy * 18
            start, end = (x + dx * 10, y + dy * 10), (x + dx * 2.6, y + dy * 2.6)
            area = box(cx - 6, cy - 6, cx + 6, cy + 6).union(LineString([start, end]).buffer(2))
            if any(area.intersects(other) for other in blocked):
                continue
            blocked.append(area)
            uid = item["uid"]
            sheet.circle((cx, cy), 5.6, "A-TAG", uid)
            sheet.fit_text(
                cx, cy - 1, item["mark"], 9, 2.2, bold=True, align="center", source=uid, layer="A-TAG"
            )
            incoming, outgoing = item["inflow_m3_h"] > 0, item["outflow_m3_h"] > 0
            if incoming != outgoing:
                if outgoing:
                    start, end = end, start
                arrow(sheet, start, end, "M-FLOW", uid)
            links.append((item["mark"], (cx - 6, cy - 6, cx + 6, cy + 6)))
    return links


def _table(book, view, sheet, links):
    rows = []
    for p in view.rows:
        values = [
            p["mark"],
            book.number(book.sheet_for_mark[p["mark"]]),
            label(p["uid"], "SEE CSV", 43, 2.25),
            f"{p['glass_m2']:.3f}",
            f"{p['fraction'] * 100:g}",
            f"{p['opening_m2']:.4f}",
            f"{p['applied_pa']:+g}",
            f"{p['differential_pa']:+.3f}",
            f"{p['inflow_m3_h'] + 0:.2f}",
            f"{p['outflow_m3_h'] + 0:.2f}",
        ]
        rows.append((p["uid"], values))
    y = table(
        sheet,
        "CONTAM     /     STEADY CASE     /     ASSUMED OPEN FRACTION AND APPLIED PRESSURE",
        (22, 36, 47, 32, 27, 32, 34, 30, 35, 35),
        (
            "MARK",
            "SHEET",
            "MODEL ID",
            "GLASS m2",
            "OPEN %",
            "FREE m2",
            "APPLIED Pa",
            "PATH Pa",
            "IN m3/h",
            "OUT m3/h",
        ),
        rows,
    )
    for i, p in enumerate(view.rows):
        links.append(
            book.jump(view, book.sheet_for_mark[p["mark"]], (7.3, y - 10 * i - 9.7, 64.7, y - 10 * i - 0.3))
        )


def _notes(book, view, sheet, hidden):
    data = book.analysis
    light, sky, air = data["daylight"], data["sky"], data["airflow"]
    source = data["study_sha256"]
    strip(
        sheet,
        290,
        "RADIANCE    /    OVERCAST",
        [
            sky["local_time"].replace("T", "   ") + "   LST",
            f"Diffuse horizontal   {sky['diffuse_horizontal_lux']:g} lx",
            "Plane above floor   " + mm(light["workplane_above_floor_m"]) + " mm",
            f"{light['point_count']} sensors   /   values in lx",
            f"{hidden} labels in daylight.csv only" if hidden else "Each cross marks a grid point.",
        ],
        source=source,
    )
    strip(
        sheet,
        249,
        "DAYLIGHT    /    GRID SUMMARY",
        [
            f"Minimum    {light['minimum_lux']:.1f} lx",
            f"Mean          {light['mean_lux']:.1f} lx",
            f"Maximum   {light['maximum_lux']:.1f} lx",
            f"Mean daylight factor   {light['daylight_factor_percent']:.2f} %",
            "One sky and time only.",
        ],
        source=source,
    )
    strip(
        sheet,
        208,
        "STEADY FLOW    /    SEPARATE CASE",
        [
            f"Isothermal   {air['isothermal_c']:g} C   /   incl. leakage",
            f"Inflow / outflow   {air['inflow_m3_h']:.1f} / {air['outflow_m3_h']:.1f} m3/h",
            "Arrows show one-way flows only.",
            "Room plan     " + book.number(view.room["plan"]),
            "Annual energy     " + book.number("A01"),
        ],
        source=source,
    )


def draw(book, view):
    room = view.room
    frame = fit(room_shape(room).bounds, width=238, height=133, centre=(172, 184))
    sheet = book.start(view, frame, north=True)
    outline(sheet, room)
    blocked, hidden = _grid(sheet, room, book.analysis["sensors"], book.analysis["study_sha256"])
    links = [
        book.jump(view, book.sheet_for_mark[key], area)
        for key, area in _flow(sheet, room, view.rows, blocked)
    ]
    _table(book, view, sheet, links)
    _notes(book, view, sheet, hidden)
    links.extend(
        (book.jump(view, room["plan"], (338, 178, 412, 183)), book.jump(view, "A01", (338, 172, 412, 177.9)))
    )
    return book.finish(view, sheet, "ILLUMINANCE IN lx   /   STEADY AIRFLOW IN m3/h", links)
