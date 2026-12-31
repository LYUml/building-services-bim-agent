"""Drawing set numbering, printed hierarchy and cross-references."""

import re
from dataclasses import dataclass, replace
from math import ceil

from bsa.air_coordination.model import Level
from bsa.sheet_templates import FRAME_LAYERS, Register, draw_border, draw_title_block
from bsa.sheet_templates.binding import Jump
from bsa.sheet_templates.canvas import Frame, Sheet, text_width
from bsa.sheet_templates.grid import Grid
from bsa.sheet_templates.views import finish, strip

LAYERS = {
    **FRAME_LAYERS,
    "A-WALL": (8, 18, "#999999"),
    "A-DOOR": (8, 13, "#a9a9a9"),
    "A-ROOM": (8, 20, "#686868"),
    "A-SECTION": (7, 50, "#202020"),
    "A-PATT": (8, 13, "#858585"),
    "A-LEVEL": (8, 18, "#555555"),
    "M-OA-DUCT": (7, 40, "#101010"),
    "M-OA-AXIS": (8, 13, "#686868"),
    "M-OA-IN": (7, 18, "#333333"),
    "M-OA-JOINT": (7, 25, "#151515"),
    "M-OA-BOX": (7, 50, "#101010"),
    "M-RC-EQPM": (5, 35, "#494949"),
    "M-RC-RUN": (5, 25, "#585858"),
    "M-AIR": (7, 20, "#141414"),
    "M-HATCH": (1, 35, "#202020"),
    "M-HOLD": (1, 50, "#000000"),
    "M-DIM": (7, 18, "#181818"),
    "M-LEADER": (7, 18, "#282828"),
    "M-AXIS": (8, 13, "#616161"),
    "M-CUT": (7, 50, "#000000"),
}


@dataclass(frozen=True, slots=True)
class View:
    key: str
    title: str
    kind: str
    index: int = 0
    zone: str = ""


@dataclass(frozen=True, slots=True)
class Book:
    level: Level
    register: Register
    source: str
    views: tuple

    def number(self, view):
        return self.register.drawing_no + "-" + view.key

    def passages(self, duct):
        """Reopened crossings are ordered by duct then wall. Ranges link to the index."""
        numbers = [i for i, c in enumerate(self.level.crossings, 1) if c["duct"] == duct]
        if not numbers:
            return "-", None
        if len(numbers) == 1:
            return f"P{numbers[0]:02d}", str(300 + numbers[0])
        return f"P{numbers[0]:02d}-P{numbers[-1]:02d}", "001"

    def jumps(self, view, boxes):
        links = []
        index = self.views.index(view)
        for key, area in boxes:
            target = next(i for i, v in enumerate(self.views) if v.key == key)
            if target != index:
                links.append(Jump(index, target, area))
        return links


def book(level, register, source):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,7}", register.drawing_no) or register.hold:
        raise ValueError("Use a short drawing prefix and let the measured review determine holds")
    pages = [
        View("001", "DRAWING INDEX", "index"),
        View("101", "AIR SERVICES PLAN", "floor"),
        View("102", "OUTDOOR AIR PLAN", "supply"),
    ]
    for i in range(ceil(len(level.runs) / 15)):
        pages.append(View(f"{201 + i}", "DUCT REGISTER", "runs", i))
    for i, c in enumerate(level.crossings):
        pages.append(View(f"{301 + i}", f"WALL PASSAGE  P{i + 1:02d}", "passage", i))
    for i, zone in enumerate(sorted(level.circuits)):
        pages.append(View(f"{401 + i}", "SERVICE ACCESS  " + zone, "access", i, zone))
    if len(pages) > 18:
        raise ValueError("Divide the coordination package into smaller floor issues (18 sheets maximum)")
    return Book(level, register, source, tuple(pages))


def begin(book, view, heading, *, frame=None, subtitle=""):
    world = view.kind in ("floor", "supply")
    r = replace(
        book.register,
        drawing_no=book.number(view),
        hold="installation" if book.level.failures else "",
        north_clockwise_deg=book.register.north_clockwise_deg if world else None,
    )
    title = view.title
    sheet = Sheet(frame or Frame(1, 0, 0, (0, 0, 0.42, 0.297)), book.source, None, LAYERS)
    draw_border(sheet)
    draw_title_block(
        sheet,
        r,
        book.source,
        discipline="MECHANICAL SERVICES",
        title=title,
        page=book.views.index(view) + 1,
        pages=len(book.views),
        scaled=frame is not None,
    )
    x = 37 if r.north_clockwise_deg is not None else 15
    sheet.fit_text(x, 277, heading, 203, 4.1, bold=True)
    if subtitle:
        sheet.fit_text(329, 277, subtitle, 86, 2.35, align="right", bold=True)
    sheet.line((x, 271), (329, 271), "BSA-RULE")
    return sheet


def _references(book, frame, rows):
    """Use each printed number's position after fitting and wrapping the notes."""
    numbers = {book.number(v): v.key for v in book.views}
    for item in rows:
        if item["kind"] != "text":
            continue
        value = item["text"]
        for word in re.finditer(r"[\w-]+", value):
            if word[0] not in numbers:
                continue
            x, y = frame.paper([v / 1000 for v in item["insert"]])
            h = item["height"] / frame.scale
            bold = item.get("emphasis") == "bold"
            left = x + text_width(value[:word.start()], h, bold)
            right = left + text_width(word[0], h, bold)
            yield numbers[word[0]], (left, y - h / 2, right, y + 1.5 * h)


def close(book, view, sheet, key, caption, note, sections, links=()):
    first = len(sheet.rows)
    for y, (title, lines) in zip((290, 249, 208), sections, strict=True):
        lines = [part for line in lines for part in sheet.wrap(line, 70, 1.84)]
        if len(lines) > 5:
            raise ValueError("Too many margin notes")
        strip(sheet, y, title, lines)
    jumps = [*links, *_references(book, sheet.frame, sheet.rows[first:])]
    spec, bar = finish(
        sheet, caption, book.number(view), key, note, scaled=view.kind not in ("index", "runs")
    )
    spec["sheet"]["title"] = view.title
    if view.kind != "index":
        jumps.append(("001", (8, 8, 126, 32)))
    return spec, bar, book.jumps(view, jumps)


def table(sheet, x, top, widths, title, labels, rows, step=9):
    grid = Grid(sheet, x, top, widths, len(rows), step)
    y = grid.draw(title, labels)
    for i, row in enumerate(rows):
        if len(row) != len(widths):
            raise ValueError("Incorrect schedule row")
        for j, item in enumerate(row):
            grid.cell(y, i, j, str(item), bold=j == 0, h=2.25)
    return y


def label(sheet, x, y, text, width=95, h=2.25, **kwargs):
    return sheet.fit_text(x, y, text, width, h, **kwargs)


def panel_key(hand):
    return "L" if hand == "left" else "R"


def state(data):
    if data is None:
        return "OPEN"
    hands = [
        panel_key(hand)
        for hand, rows in data["scenarios"].items()
        if all(p["clear_in_model"] for p in rows.values())
    ]
    return " + ".join(hands) or "HOLD"


def sheet_number(book, key):
    return book.register.drawing_no + "-" + key
