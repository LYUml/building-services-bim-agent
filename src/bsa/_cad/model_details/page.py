"""Compose a formal duct reference plan and two eight-row keys."""

from ..model_plan import cut
from ..model_plan.layout import graphic_scale
from ..model_plan.page import LAYERS as PLAN_LAYERS
from ..model_schedules.values import size, value
from ..sheet_templates import draw_border, draw_title_block, printable
from ..sheet_templates.a3 import PLAN_CENTRE
from ..sheet_templates.canvas import Frame, Sheet, text_width
from ..sheet_templates.grid import Grid
from . import key_plan, profile

TITLE = "DUCT LAYOUT DETAIL"
LAYERS = {
    **PLAN_LAYERS,
    "M-TAG": (7, 25, "#111111"),
    "A-KEY": (8, 13, "#828282"),
    "M-KEY": (7, 50, "#111111"),
}


def frame(view):
    scale = view["scale"]
    x0, y0, x1, y1 = view["bounds_m"]
    x, y = PLAN_CENTRE
    return Frame(scale, (x0 + x1) * 500 - x * scale, (y0 + y1) * 500 - y * scale, (x0, y0, x1, y1))


def _key(sheet, x, rows, issues, *, devices=False):
    if devices:
        title = "EQUIPMENT AND TERMINALS"
        widths = (15, 50, 27, 24, 24, 25)
        headings = ("REF", "MARK", "Z (m)", "Q (L/s)", "REQ. (L/s)", "GRID")
    else:
        title = "DUCT INLET REFERENCES"
        widths = (15, 17, 17, 41, 25, 25, 25)
        headings = ("REF", "GRID", "TYPE", "SIZE (mm)", "Z (m)", "L (m)", "Q (L/s)")
    grid = Grid(sheet, x, 75, widths, 8)
    top = grid.draw(title + ("   /   FIRST 8" if len(rows) > 8 else ""), headings)
    for i, row in enumerate(rows[:8]):
        z = value(row["origin_m"][2] if row["origin_m"] else None, 3)
        q = value(row["flow_l_s"])
        if devices:
            cells = (row["ref"], row["mark"], z, q, value(row.get("target_l_s")), row["grid"])
        else:
            kind = "FLEX" if row["role"] == "flex_duct" else row["system_code"]
            cells = (row["ref"], row["grid"], kind, size(row), z, value(row["measured_length_m"], 3), q)
        for j, (text, width) in enumerate(zip(cells, widths, strict=True)):
            text = text or "-"
            if not printable(text) or text == "INDEX" or text_width(text, 1.8) > width - 2.5:
                issues.append(dict(uid=row["uid"], field=headings[j], reason="detail_index_only"))
                text = "INDEX"
            grid.cell(
                top,
                i,
                j,
                text,
                source=row["uid"],
                bold=j == 0,
                target=devices and j == 4 and text not in ("-", "INDEX"),
                calculated=j == (5 if devices else 1) and text != "-",
            )
    for row in rows[8:]:
        issues.append(dict(uid=row["uid"], reason="device_on_schedule"))


def _caption(sheet, view, report):
    page = view["page"]
    sheet.circle((21, 86), 6, "BSA-RULE")
    sheet.fit_text(21, 84.5, str(page), 9, 3.3, bold=True, align="center")
    sheet.line((27, 86), (107, 86), "BSA-RULE")
    sheet.text(30, 88, TITLE, 3.1, bold=True)
    sheet.text(30, 80, "SCALE  1:" + str(view["scale"]) + "     /     SEE PLAN ON SHEET 1", 2.15)
    sheet.text(123, 89, "DUCT REFERENCES", 2.25, bold=True)
    sheet.text(123, 83, f"{len(report['tagged'])} OF {len(view['ducts'])} RUNS TAGGED", 2.15)
    if report["unplaced"]:
        sheet.fit_text(
            123, 78, "CHECK INDEX   " + " ".join(report["unplaced"]), 125, 1.96, minimum=1.82, bold=True
        )


def compose(model, schedule, register, view):
    sheet = Sheet(
        frame(view),
        schedule["observation_sha256"],
        schedule["brief_sha256"],
        cut.layers(model, LAYERS),
    )
    report, ducts, devices = profile.draw(sheet, model, schedule, view)
    draw_border(sheet)
    draw_title_block(
        sheet,
        register,
        schedule["sheet_sha256"],
        discipline="MECHANICAL SERVICES",
        title=TITLE,
        page=view["page"],
        pages=schedule["sheets"]["total"],
    )
    key_plan.draw(sheet, model, view, report["issues"])
    _caption(sheet, view, report)
    length, bar = graphic_scale(sheet)
    sheet.line((172, 7), (172, 75), "BSA-RULE")
    _key(sheet, 7, ducts[:8], report["issues"])
    if len(ducts) > 8:
        _key(sheet, 172, ducts[8:], report["issues"])
    else:
        _key(sheet, 172, devices, report["issues"], devices=True)
    return sheet.spec(length, TITLE, register.drawing_no), bar, report
