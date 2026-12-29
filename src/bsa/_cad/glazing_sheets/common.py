"""A3 frame and schedule conventions shared by the glazing views."""

from dataclasses import dataclass, replace
from functools import cached_property

from ..glass_marks import INK
from ..sheet_templates import (
    FRAME_LAYERS,
    Register,
    draw_border,
    draw_title_block,
    printable,
)
from ..sheet_templates.binding import Jump
from ..sheet_templates.canvas import Frame, Sheet, text_width
from ..sheet_templates.grid import Grid
from ..sheet_templates.views import finish

LAYERS = {
    **FRAME_LAYERS,
    "A-NET-GLASS": INK,
    "A-WALL": (7, 50, "#1C242C"),
    "A-GLAZ": (151, 50, "#135879"),
    "A-KEY": (151, 50, "#135879"),
    "A-TAG": (151, 50, "#135879"),
    "M-FLOW": (151, 50, "#135879"),
    "A-SYMB": (8, 18, "#547687"),
    "A-PROJ": (8, 18, "#5C6368"),
    "A-NOTE": (7, 25, "#182E3D"),
    "M-DIM": (7, 18, "#212629"),
    "E-SENS": (7, 25, "#1C242C"),
    "E-DATA": (151, 35, "#145675"),
    "E-HEAT": (26, 50, "#91451F"),
    "E-COOL": (151, 50, "#155C79"),
}


@dataclass(frozen=True)
class View:
    key: str
    title: str
    room: dict
    rows: tuple = ()
    wall: dict | None = None
    previous: str | None = None
    following: str | None = None


@dataclass(frozen=True)
class DrawingSet:
    views: tuple
    register: Register
    identity: str
    register_hash: str | None
    analysis: dict | None

    def number(self, key):
        return self.register.drawing_no + "-" + key

    @cached_property
    def index(self):
        return {v.key: i for i, v in enumerate(self.views)}

    @cached_property
    def plan_for_wall(self):
        return {wall["view"]: v.key for v in self.views if v.key.startswith("P") for wall in v.rows}

    @cached_property
    def sheet_for_mark(self):
        return {pane["mark"]: v.key for v in self.views if v.wall is not None for pane in v.rows}

    def jump(self, view, key, box):
        return Jump(self.index[view.key], self.index[key], box)

    def start(self, view, frame, *, north=False, scaled=True):
        number = self.number(view.key)
        register = replace(self.register, drawing_no=number)
        if not north:
            register = replace(register, north_clockwise_deg=None, north_basis="")
        sheet = Sheet(frame, self.identity, None, LAYERS)
        draw_border(sheet)
        draw_title_block(
            sheet,
            register,
            self.register_hash or self.identity,
            discipline="BUILDING PERFORMANCE",
            title=view.title,
            page=self.index[view.key] + 1,
            pages=len(self.views),
            scaled=scaled,
        )
        return sheet

    def finish(self, view, sheet, note, links, *, scaled=True):
        for key, caption, y in ((view.previous, "FROM", 283), (view.following, "CONT. ON", 276)):
            if key:
                sheet.fit_text(332, y, caption + "   " + self.number(key), 55, 2.3, align="right", bold=True)
                links.append(self.jump(view, key, (277, y - 2, 335, y + 4)))
        spec, bar = finish(
            sheet, view.title, self.number(view.key), view.key.split("-")[0], note, scaled=scaled
        )
        return spec, bar, links


def fit(bounds, *, width=256, height=150, centre=(172, 185)):
    x0, y0, x1, y1 = bounds
    for scale in (5, 10, 15, 20, 25, 30, 40, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500):
        if (x1 - x0) * 1000 <= width * scale and (y1 - y0) * 1000 <= height * scale:
            return Frame(
                scale, (x1 + x0) * 500 - centre[0] * scale, (y1 + y0) * 500 - centre[1] * scale, bounds
            )
    raise ValueError("Survey geometry exceeds the supported A3 plotting scales")


def label(value, backup, width, h=2.1):
    if not value or not printable(value) or text_width(value, h, True) > width:
        return backup
    return value


def mm(value):
    """Dimensions use millimetres with at most two decimal places."""
    return f"{value * 1000:z.2f}".rstrip("0").rstrip(".") or "0"


def table(sheet, title, widths, headings, rows):
    if sum(widths) != 330 or not 1 <= len(rows) <= 4:
        raise ValueError("Expected up to four schedule rows across the plan")
    grid = Grid(sheet, 7, 50 + 10 * len(rows), widths, len(rows), step=10)
    y = grid.draw(title, headings)
    for i, (source, values) in enumerate(rows):
        if len(values) != len(widths):
            raise ValueError("Incomplete drawing schedule")
        for j, text in enumerate(values):
            grid.cell(y, i, j, text, source=source, bold=j == 0, h=2.25)
    return y
