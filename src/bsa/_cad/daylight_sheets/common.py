"""Drawing data and navigation shared by daylight maps and the numerical register."""

from dataclasses import dataclass, replace

from ..sheet_templates import Register, draw_border, draw_title_block
from ..sheet_templates.binding import Jump
from ..sheet_templates.canvas import Sheet
from ..sheet_templates.views import finish
from .bands import LAYERS


@dataclass(frozen=True)
class Case:
    name: str
    geometry: dict
    report: dict
    points: tuple
    values: tuple
    height: float
    readings_hash: str
    report_hash: str
    optics: dict


@dataclass(frozen=True)
class View:
    key: str
    title: str
    case: Case | None = None
    delta: bool = False


@dataclass(frozen=True)
class Book:
    register: Register
    register_hash: str
    views: tuple[View, ...]
    cases: tuple[Case, ...]
    settings: dict
    sky: dict
    status: str
    comparison: dict | None
    differences: tuple
    flags: tuple
    source: str

    def number(self, view):
        return self.register.drawing_no + "-" + view.key

    def start(self, view, frame):
        register = replace(self.register, drawing_no=self.number(view))
        sheet = Sheet(frame, self.source, None, LAYERS)
        draw_border(sheet)
        draw_title_block(
            sheet,
            register,
            self.register_hash,
            discipline="DAYLIGHT ANALYSIS",
            title=view.title,
            page=self.views.index(view) + 1,
            pages=len(self.views),
            scaled=view.case is not None,
        )
        return sheet

    def finish(self, view, sheet, caption):
        links = []
        current = self.views.index(view)
        for target, item in enumerate(self.views):
            x = 198 + target * 19
            layer = "BSA-INK" if target == current else "E-REVIEW"
            sheet.fit_text(x, 280, self.number(item), 16, 2.28, align="center", layer=layer, bold=True)
            if target != current:
                links.append(Jump(current, target, (x - 9, 277, x + 9, 285)))
            else:
                sheet.line((x - 7, 278.5), (x + 7, 278.5), layer)
        spec, bar = finish(
            sheet, view.title, self.number(view), view.key, caption, scaled=view.case is not None
        )
        return spec, bar, links


def head(sheet, book, caption):
    sheet.fit_text(37, 280, caption, 147, 3.2, bold=True)
    sheet.line((37, 276.5), (181, 276.5), "BSA-RULE")
    held = book.status == "hold"
    text = "HOLD   /   NUMERICAL REVIEW" if held else "SENSITIVITY TEST ONLY"
    sheet.fit_text(340, 283, text, 70, 2.72, layer="E-HOLD" if held else "E-REVIEW", bold=True)
    sheet.line((337, 279.5), (413, 279.5), "BSA-RULE")
    action = "No design decision from these runs." if held else "Review all assumptions before use."
    sheet.text(340, 274, action, 2.15)
    sheet.text(340, 269, "Single sky. No annual or glare claim.", 2.15)
