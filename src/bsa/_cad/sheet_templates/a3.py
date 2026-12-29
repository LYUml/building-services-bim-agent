"""A3 landscape review border, right-hand register, revision rows and sign-off space.

All measurements use paper millimetres. The discipline supplies the plan, notes,
legend and schedules. The register cannot request any form of issue approval.
"""

from math import cos, radians, sin

FRAME_LAYERS = {
    "BSA-FRAME": (7, 50, "#101010"),
    "BSA-RULE": (7, 35, "#101010"),
    "BSA-GRID": (7, 18, "#222222"),
    "BSA-INK": (7, 25, "#101010"),
    "BSA-NOTE": (7, 18, "#272727"),
    "BSA-ALERT": (7, 35, "#111111"),
}

LEFT, BASE, RIGHT, TOP = 7, 7, 413, 290
STRIP = 337
REGISTER_TOP = 169
PLAN_CENTRE = (172, 184)
PLAN_SIZE = (282, 164)
LABEL_REGION = (16, 99, 329, 278)


def draw_border(sheet):
    sheet.path([(LEFT, BASE), (RIGHT, BASE), (RIGHT, TOP), (LEFT, TOP)], "BSA-FRAME", closed=True)
    sheet.line((STRIP, BASE), (STRIP, TOP), "BSA-FRAME")
    for x, dx in ((0, 1), (420, -1)):
        for y, dy in ((0, 1), (297, -1)):
            sheet.line((x + dx * 1, y + dy * 1), (x + dx * 6, y + dy * 1))
            sheet.line((x + dx * 1, y + dy * 1), (x + dx * 1, y + dy * 6))
    # Keep centre marks outside the usable label area on full table pages.
    for a, b in (
        ((210, 3), (210, 7.75)),
        ((210, 289.25), (210, 294)),
        ((3, 148.5), (7.75, 148.5)),
        ((412.25, 148.5), (417, 148.5)),
    ):
        sheet.line(a, b, "BSA-RULE")


def _revisions(sheet, r, source):
    for x in (346, 365, 397, 405):
        sheet.line((x, 137), (x, REGISTER_TOP))
    for y in (143, 149.5, 156, 162.5):
        sheet.line((STRIP, y), (RIGHT, y))
    for x, value in [(341.5, "REV."), (355.5, "DATE"), (381, "DESCRIPTION"), (401, "BY"), (409, "CHK.")]:
        sheet.text(x, 139, value, 1.72, align="center", bold=True)
    if r.revision:
        for x, value, width in ((341.5, r.revision, 8), (355.5, r.date, 18), (381, r.change, 30)):
            sheet.fit_text(x, 145.2, value, width, 1.9, source=source, align="center", minimum=1.72)


def _north(sheet, angle, source):
    if angle is None:
        return
    x, y = 22, 275
    a = radians(angle)

    def p(u, v):
        return (x + cos(a) * u + sin(a) * v, y - sin(a) * u + cos(a) * v)

    sheet.circle((x, y), 6.1, "BSA-GRID", source)
    sheet.path([p(-3, -4), p(0, 7.6), p(3, -4), p(0, -1)], "BSA-RULE", source, closed=True)
    for i in range(1, 9):
        sheet.line(p(0, 7.6), p(i / 3, -1 - i / 3), "BSA-INK", source)
    a, b = p(0, 10.3)
    sheet.text(a, b - 1.17, "N", 2.45, source=source, align="center", bold=True)


def draw_title_block(sheet, r, source, *, discipline, title, page=1, pages=1, scaled=True):
    t = sheet.text
    for y in (REGISTER_TOP, 137, 116, 105, 80, 53, 38, 18):
        sheet.line((STRIP, y), (RIGHT, y), "BSA-RULE")
    _revisions(sheet, r, source)
    if scaled:
        _north(sheet, r.north_clockwise_deg, source)
    for x in (362, 387):
        sheet.line((x, 116), (x, 137))
    for x, value in ((339, "PREPARED BY"), (364, "CHECKED BY"), (389, "APPROVED BY")):
        t(x, 132.5, value, 1.72)
    t(349.5, 122, "BSA", 2.6, align="center")
    label = {"mounting_height": "HOLD   /   MOUNTING HEIGHT", "installation": "INSTALLATION ON HOLD"}
    t(375, 111.7, label.get(r.hold, "FOR COORDINATION ONLY"), 2.4, align="center", bold=True)
    t(375, 106.7, "NOT FOR CONSTRUCTION", 2.1, align="center")
    t(339, 100.5, "PROJECT", 1.85)
    if r.project:
        lines = sheet.wrap(r.project, 71, 3.0, bold=True)
        if len(lines) > 2:
            raise ValueError("Use a shorter project name on the sheet")
        for i, line in enumerate(lines):
            t(339, 92.5 - i * 6, line, 3, source=source, bold=True)
    t(339, 75.5, "DRAWING TITLE", 1.85)
    sheet.fit_text(339, 69, discipline, 71, 2.5, bold=True)
    sheet.fit_text(339, 62, title, 71, 3.3, bold=True)
    if r.level:
        sheet.fit_text(339, 56, r.level, 71, 2.45, source=source)
    for x in (369, 395):
        sheet.line((x, 38), (x, 53))
    for x, value in ((339, "SCALE"), (371, "DATE"), (397, "SHEET")):
        t(x, 48.5, value, 1.85)
    t(339, 41, "1:" + str(sheet.frame.scale) + " @ A3" if scaled else "NTS", 2.55, bold=True)
    if r.date:
        sheet.fit_text(371, 41, r.date, 22, 2.35, source=source)
    sheet.fit_text(397, 41, f"{page} OF {pages}", 14, 2.3, minimum=1.72)
    for x in (360, 401):
        sheet.line((x, 18), (x, 38))
    for x, value in ((339, "PROJECT NO."), (362, "DRAWING NO."), (403, "REV.")):
        t(x, 33.5, value, 1.85)
    for x, value, width, h in (
        (339, r.project_no, 19, 2.5),
        (362, r.drawing_no, 37, 3.75),
        (403, r.revision, 8, 2.75),
    ):
        if value:
            sheet.fit_text(x, 23.3, value, width, h, source=source, bold=True)
    t(339, 10.4, "BSA", 4.1, bold=True)
    sheet.line((356, 7), (356, 18))
    t(359, 11.4, "BUILDING SERVICES AGENT", 2.2, bold=True)
