"""ENU room locator with a true section trace and left-looking cut arrows."""

from .common import arrow, strip


def draw(sheet, room, *, notes=True):
    coords = [v for loop in room.loops for v in loop]
    xy = tuple(zip(*coords, strict=True))[:2]
    mid = [(max(c) + min(c)) / 2 for c in xy]
    factor = min(span / (max(c) - min(c)) for span, c in zip((48, 35), xy, strict=True))

    def paper(x, y, *_):
        return 374 + (x - mid[0]) * factor, 256 + (y - mid[1]) * factor

    v = room.view
    dx, dy = v["axis_xy"]
    ox, oy = v["origin_m"]

    def at(t):
        return paper(ox + t * dx, oy + t * dy)

    room_id = room.checks["room"]
    for loop in room.loops:
        sheet.path([paper(*q) for q in loop], "A-KEY", room_id, closed=True)
    start, end = map(at, v["room_x_m"])
    for pt, sign in ((start, -1), (end, 1)):
        x, y = pt[0] + sign * 3.8 * dx, pt[1] + sign * 3.8 * dy
        sheet.line(pt, (x, y), "M-KEY", room_id)
        arrow(sheet, (x + dy * 5, y - dx * 5), (x, y), "M-KEY", room_id)
    sheet.line(start, end, "BSA-GRID", room_id)
    for k in ("intake", "outlet", "unit"):
        item = v["items"][k]
        x0, x1 = item["x_m"]
        offset = item["width_m"] * factor / 2
        corners = []
        for t, j in ((x0, -1), (x1, -1), (x1, 1), (x0, 1)):
            x, y = at(t)
            corners.append((x - j * offset * dy, y + j * offset * dx))
        sheet.path(corners, "M-KEY", item["uid"], closed=True)
    arrow(sheet, (405, 262), (405, 274), "BSA-RULE", room_id, size=3.1)
    sheet.text(405, 276, "N", 2.5, align="center", bold=True)
    strip(sheet, 290, "CUT LOCATION    /    NTS", ())
    grids = "   ".join(room.grids)
    sheet.fit_text(
        375,
        228.5,
        room.detail + "    GRID   " + (grids or "SEE PLAN"),
        70,
        2.2,
        align="center",
        source=room_id,
        bold=True,
    )
    if not notes:
        return
    axis = v["azimuth_deg"]
    lines = (
        f"ROOM   {room_id}",
        f"FLOOR   {v['floor_m']:+.3f} m   /   MODEL DATUM",
        f"RETURN TO SUPPLY   {axis:.1f} deg CW FROM N",
        "DASHED BOXES RESERVE SPACE.",
        "SOLID UNIT OUTLINE ASSUMES",
        "CENTRED CASING ON THE AIR AXIS." if room.installation["casing"] else "NO CASING DATA. VERIFY TYPE.",
        "CHECK PORTS, HAND AND ACCESS.",
        "HATCHED AREAS ARE CUT SOLIDS.",
        "OPENING LIMITS ARE REFERENCES.",
    )
    if not room.installation["casing"]:
        lines = (*lines[:4], "CASING OUTLINE OMITTED.", *lines[5:])
    strip(sheet, 224, "DATUM AND ASSUMPTIONS", lines, step=4.78, source=room_id)
