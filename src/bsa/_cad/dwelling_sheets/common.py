"""Drawing data and A3 register shared by the schedules and room cuts."""

from dataclasses import dataclass, replace
from math import dist

from ..sheet_templates import FRAME_LAYERS, Register, draw_border, draw_title_block
from ..sheet_templates.canvas import Sheet

LAYERS = {
    **FRAME_LAYERS,
    "A-CUT": (7, 50, "#222222"),
    "A-PATT": (8, 13, "#888888"),
    "A-OPEN": (8, 18, "#626262"),
    "A-LEVEL": (8, 18, "#535353"),
    "A-KEY": (8, 20, "#626262"),
    "M-KEY": (7, 40, "#121212"),
    "M-ENV": (8, 20, "#4C4C4C"),
    "M-NODE": (7, 50, "#101010"),
    "M-SAD": (1, 35, "#111111"),
    "M-RAD": (6, 35, "#111111"),
    "M-AXIS": (8, 13, "#555555"),
    "M-DIM": (7, 18, "#181818"),
    "M-LEADER": (7, 18, "#161616"),
}


@dataclass(frozen=True, slots=True)
class Room:
    performance: dict
    checks: dict
    installation: dict
    loops: tuple
    plan: Register
    details: tuple
    grids: tuple
    section_no: str
    model_hash: str
    held: bool
    disagreement: bool

    @property
    def zone(self):
        return self.checks["zone"]

    @property
    def view(self):
        return self.installation["section"]

    @property
    def access_no(self):
        if "access" in self.installation:
            return f"M-A{int(self.section_no.removeprefix('M-')) - 300:02d}"
        return None

    @property
    def detail(self):
        return self.plan.drawing_no + " / " + (",".join(map(str, self.details)) or "INDEX")

    @property
    def use(self):
        return self.performance["use"].replace("_", " ")


def start(frame, register, number, title, identity, *, scaled, page=1, pages=1):
    r = replace(register, drawing_no=number, north_clockwise_deg=None, north_basis="")
    sheet = Sheet(frame, identity, None, LAYERS)
    draw_border(sheet)
    draw_title_block(
        sheet,
        r,
        identity,
        discipline="MECHANICAL SERVICES",
        title=title,
        page=page,
        pages=pages,
        scaled=scaled,
    )
    return sheet


def finish(sheet, title, number, key, note, *, scaled):
    sheet.line((7, 34), (337, 34), "BSA-RULE")
    sheet.circle((21, 20), 6, "BSA-RULE")
    sheet.fit_text(21, 18.6, key, 9, 3.1, bold=True, align="center")
    sheet.line((27, 20), (122, 20), "BSA-RULE")
    sheet.fit_text(30, 22, title, 91, 3.15, bold=True)
    sheet.fit_text(30, 14.7, note, 91, 2.12)
    sheet.text(134, 22, "DIMENSIONS IN mm UNLESS NOTED", 2.35, bold=True)
    sheet.text(134, 14.7, "VERIFY SITE LEVELS AND CLEARANCES. DO NOT SCALE.", 2.12)
    scale = sheet.frame.scale
    length = next(v for v in (5000, 2000, 1000, 500, 200, 100) if v <= 55 * scale) if scaled else 50
    width = length / scale
    a, b = (295 - width / 2, 16), (295 + width / 2, 16)
    sheet.line(a, b, "BSA-RULE")
    for fraction in (0, 0.5, 1):
        x = a[0] + width * fraction
        sheet.line((x, 14.5), (x, 17.5), "BSA-INK")
        if scaled:
            sheet.text(x, 19, f"{length * fraction:g}", 2.05, align="center")
    sheet.text(
        295, 24, "GRAPHIC SCALE (mm)" if scaled else "50 mm PRINT CHECK", 2.15, bold=True, align="center"
    )
    return sheet.spec(length, title, number), (a, b)


def dash(sheet, a, b, layer, source, *, pitch=3.3):
    length = dist(a, b)
    if length < 0.01:
        return
    n = max(1, round(length / pitch))

    def point(i):
        t = i / n
        return tuple(u + (v - u) * t for u, v in zip(a, b, strict=True))

    for i in range(n):
        sheet.line(point(i), point(i + 0.63), layer, source)


def rect(sheet, x0, y0, x1, y1, layer, source, *, dashed=False):
    points = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    if dashed:
        for a, b in zip(points, points[1:] + points[:1], strict=True):
            dash(sheet, a, b, layer, source)
    else:
        sheet.path(points, layer, source, closed=True)


def arrow(sheet, a, b, layer, source, size=1.8):
    d = dist(a, b)
    if d < 0.1:
        raise ValueError("Arrow too short to orient")
    dx, dy = ((v - u) / d for u, v in zip(a, b, strict=True))

    def tip(k):
        return b[0] - size * (dx + 0.36 * dy * k), b[1] - size * (dy - 0.36 * dx * k)

    sheet.line(a, b, layer, source)
    sheet.path([tip(1), b, tip(-1)], layer, source)


def strip(sheet, y, title, lines, *, step=5.1, source=None):
    if y < 290:
        sheet.line((337, y), (413, y), "BSA-RULE")
    sheet.fit_text(340, y - 5.6, title, 70, 2.5, bold=True)
    sheet.line((337, y - 8), (413, y - 8))
    for i, line in enumerate(lines):
        sheet.fit_text(340, y - 13.2 - step * i, line, 70, 2.08, minimum=1.84, source=source)
