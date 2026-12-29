"""Paginate tables by the same ordered room list and retain a common sheet index."""

from dataclasses import replace

from ..sheet_templates import printable
from ..sheet_templates.canvas import Frame
from ..sheet_templates.grid import Grid
from .common import finish, start

ROWS = 8


def _grid(sheet, top, definition, rooms):
    title, get, widths, headings, note = definition
    if sum(widths) != 330:
        raise ValueError("Table does not fill the A3 drawing field")
    rows = Grid(sheet, 7, top, widths, ROWS, step=7.6)
    body = rows.draw(title, headings)
    for i, r in enumerate(rooms):
        values = get(r)
        if len(values) != len(widths):
            raise ValueError("Incomplete room schedule")
        for j, s in enumerate(values):
            if not printable(s):
                raise ValueError("Expected a printable room or catalogue identifier")
            emphasis = not j or s in ("HOLD", "FAIL", "CHECK", "REVIEW")
            rows.cell(body, i, j, s, bold=emphasis, h=2.22, source=r.zone, calculated=j > 0)
    sheet.line((7, top - 76.8), (337, top - 76.8))
    sheet.fit_text(10, top - 82.1, note, 324, 2.1, minimum=1.89, source=sheet.identity)


def compose(template, rooms, summary, brief, identity, *, page=1, pages=1):
    if not (1 <= len(rooms) <= ROWS and 1 <= page <= pages):
        raise ValueError("Expected a nonempty group and valid schedule page")
    data = summary["installation"]
    hold = (
        "mounting_height" if data["height_failures"] else "installation" if data["status"] == "hold" else ""
    )
    r = replace(rooms[0].plan, level="ALL SERVED FLOORS", hold=hold)
    sheet = start(
        Frame(1, 0, 0, (0, 0, 0.42, 0.297)),
        r,
        template.NUMBER,
        template.TITLE,
        identity,
        scaled=False,
        page=page,
        pages=pages,
    )
    if rooms[0].access_no:
        summary = dict(summary, guard=rooms[0].installation["guard"])
    template.notes(sheet, summary, brief)
    for y, table in zip((290, 205, 120), template.tables(summary), strict=True):
        _grid(sheet, y, table, rooms)
    note = f"ZONES   {rooms[0].zone}  TO  {rooms[-1].zone}"
    return finish(sheet, template.TITLE, template.NUMBER, str(page), note, scaled=False)
