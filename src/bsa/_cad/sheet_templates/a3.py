"""A3 landscape review border, right-hand register, revision rows and sign-off space.

All measurements use paper millimetres. The discipline supplies the plan, notes,
legend and schedules. The register cannot request any form of issue approval.
"""

from math import cos, radians, sin

from .register import printable
from .styles import resolve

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
FIELD_HEIGHT = 2.0
VALUE_HEIGHT = 2.5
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


def _revisions(sheet, r, source, style):
    for x in (346, 365, 397, 405):
        sheet.line((x, 137), (x, REGISTER_TOP))
    for y in (143, 149.5, 156, 162.5):
        sheet.line((STRIP, y), (RIGHT, y))
    for x, value in [(341.5, "REV."), (355.5, "DATE"), (381, "DESCRIPTION"), (401, "BY"), (409, "CHK.")]:
        sheet.text(x, 139, value, FIELD_HEIGHT, align="center", bold=True)
    if r.revision:
        for x, value, width in ((341.5, r.revision, 8), (355.5, r.date, 18), (381, r.change, 30)):
            style.fit(sheet, x, 145.2, value, width, FIELD_HEIGHT, source=source, align="center", minimum=1.72)


def _north(sheet, angle, source):
    if angle is None:
        return
    # Keep the entire sweep between the locator ticks and the outer dimensions.
    # The letter stays upright while the two-tone pointer turns with project north.
    x, y = 22.5, 275
    c, s = cos(radians(angle)), sin(radians(angle))

    def p(u, v):
        return (x + c * u + s * v, y - s * u + c * v)

    tip = p(0, 6.3)
    sheet.circle((x, y), 3.5, "BSA-GRID", source)
    sheet.path([p(-2, 3.5), tip, p(2, 3.5)], "BSA-RULE", source, closed=True)
    for i in range(8):
        sheet.line(tip, p(i / 4, 3.5), "BSA-INK", source)
    sheet.text(x, y - VALUE_HEIGHT / 2, "N", VALUE_HEIGHT, source=source, align="center", bold=True)


def draw_title_block(sheet, r, source, *, discipline, title, page=1, pages=1, scaled=True):
    if not all(printable(v) and v.strip() for v in (discipline, title)):
        raise ValueError("Use printable ASCII without CAD escapes for discipline and drawing title")
    style = resolve(r.sheet_style)
    t = sheet.text
    for y in (REGISTER_TOP, 137, 116, 105, 80, 53, 38, 18):
        sheet.line((STRIP, y), (RIGHT, y), "BSA-RULE")
    _revisions(sheet, r, source, style)
    if scaled:
        _north(sheet, r.north_clockwise_deg, source)
    for x in (362, 387):
        sheet.line((x, 116), (x, 137))
    for x, value in ((349.5, "PREPARED BY"), (374.5, "CHECKED BY"), (400, "APPROVED BY")):
        t(x, 132.5, value, FIELD_HEIGHT, align="center")
    t(349.5, 122, "BSA", VALUE_HEIGHT, align="center")
    label = {"mounting_height": "HOLD   /   MOUNTING HEIGHT", "installation": "INSTALLATION ON HOLD"}
    t(375, 111.7, label.get(r.hold, "FOR COORDINATION ONLY"), VALUE_HEIGHT, align="center", bold=True)
    t(375, 106.7, "NOT FOR CONSTRUCTION", style.warning_mm, align="center")
    t(339, 100.5, "PROJECT", FIELD_HEIGHT)
    if r.project:
        lines = sheet.wrap(r.project, 71, style.project_mm, bold=True)
        if len(lines) > 2:
            raise ValueError("Use a shorter project name on the sheet")
        for i, line in enumerate(lines):
            t(339, 92.5 - i * 6, line, style.project_mm, source=source, bold=True)
    t(339, 75.5, "DRAWING TITLE", FIELD_HEIGHT)
    style.fit(sheet, 339, 69, discipline, 71, VALUE_HEIGHT, bold=True)
    style.fit(sheet, 339, 62, title, 71, 3.5, bold=True)
    if r.level:
        style.fit(sheet, 339, 56, r.level, 71, VALUE_HEIGHT, source=source)
    for x in (369, 395):
        sheet.line((x, 38), (x, 53))
    for x, value in ((339, style.scale_heading), (371, "DATE"), (397, "SHEET")):
        t(x, 48.5, value, FIELD_HEIGHT)
    t(339, 41, "1:" + str(sheet.frame.scale) + " @ A3" if scaled else "NTS", VALUE_HEIGHT, bold=True)
    if r.date:
        style.fit(sheet, 371, 41, r.date, 22, VALUE_HEIGHT, source=source)
    style.fit(sheet, 397, 41, f"{page} OF {pages}", 14, VALUE_HEIGHT, minimum=1.72)
    for x in (360, 401):
        sheet.line((x, 18), (x, 38))
    for x, value in ((339, "PROJECT NO."), (362, "DRAWING NO."), (403, "REV.")):
        t(x, 33.5, value, FIELD_HEIGHT)
    for x, value, width, h in (
        (339, r.project_no, 19, VALUE_HEIGHT),
        (362, r.drawing_no, 37, style.drawing_no_mm),
        (403, r.revision, 8, style.revision_mm),
    ):
        if value:
            style.fit(sheet, x, 23.3, value, width, h, source=source, bold=True)
    style.fit(sheet, 339, 10.4, "BSA", 16, 4.0, bold=True)
    sheet.line((356, 7), (356, 18))
    t(359, 11.4, "BUILDING SERVICES AGENT", VALUE_HEIGHT, bold=True)
