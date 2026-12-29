"""One physical A3 schedule sheet, with a common drawing register and a paper check."""

from ..sheet_templates import draw_border, draw_title_block
from ..sheet_templates.a3 import FRAME_LAYERS, LEFT, STRIP, TOP
from ..sheet_templates.canvas import Frame, Sheet
from .tables import draw_table

TITLE = "AIR AND SPACE SCHEDULES"


def _notes(sheet):
    groups = (
        (
            "READING THE TABLES",
            (
                "GRID REFERS TO SHEET 1.",
                "INLET OR INSERTION POINTS IN m.",
                "SPACE GRID USES AN INTERIOR POINT.",
                "Z IS ABOVE THE PROJECT DATUM.",
                "D PREFIX INDICATES DIAMETER.",
                "L IS THE RECORDED RUN LENGTH.",
            ),
        ),
        (
            "AIR QUANTITIES",
            (
                "Q IS THE MODEL VALUE IN L/s.",
                "REQ. IS THE SEPARATE DESIGN INPUT.",
                "A IS NOMINAL INLET AREA IN m2.",
                "V = Q / (1000 x A) AT THE INLET.",
                "FLOW MAY CHANGE AFTER A TAP.",
                "NO PRESSURE CHECK IS IMPLIED.",
            ),
        ),
        (
            "CHECKS AND LIMITS",
            (
                "H x A USES PLAN AREA LESS VOIDS.",
                "POINTS COUNT LOCATED TERMINALS.",
                "CONFIRM AREAS SERVED SEPARATELY.",
                "HOLD REQUIRES FURTHER EVIDENCE.",
                "DASH INDICATES NO VALUE OR CHECK.",
                "INDEX REFERS TO SCHEDULE.JSON.",
            ),
        ),
    )
    for n, (heading, lines) in enumerate(groups):
        y = TOP - 40 * n
        if n:
            sheet.line((STRIP, y), (413, y), "BSA-RULE")
        sheet.text(340, y - 5.6, heading, 2.55, bold=True)
        sheet.line((STRIP, y - 8), (413, y - 8))
        for i, line in enumerate(lines):
            sheet.fit_text(340, y - 13.1 - i * 4.77, line, 70.5, 2.04, minimum=1.86)


def _footer(sheet, page, notes):
    sheet.circle((21, 20), 6, "BSA-RULE")
    sheet.fit_text(21, 18.6, str(page), 9, 3.1, bold=True, align="center")
    sheet.line((27, 20), (106, 20), "BSA-RULE")
    sheet.text(30, 22, TITLE, 3.1, bold=True)
    sheet.text(30, 14.8, "REFER TO AIR DISTRIBUTION PLAN", 2.12)
    sheet.text(124, 22, "SCHEDULE BASIS", 2.35, bold=True)
    basis = "SEE MODEL INDEX FOR FULL PRECISION AND IDENTITIES."
    if notes:
        basis = f"{len(notes)} FIELDS IN MODEL INDEX ONLY. REFER TO SCHEDULE.JSON."
    sheet.fit_text(124, 15, basis, 120, 2.04)
    a, b = (270, 18), (320, 18)
    sheet.line(a, b, "BSA-RULE")
    for x in (270, 295, 320):
        sheet.line((x, 16), (x, 20), "BSA-INK")
    sheet.text(295, 23, "50 mm PRINT CHECK", 2.2, align="center", bold=True)
    return a, b


def compose(schedule, register, sections, page):
    frame = Frame(1, 0, 0, (0, 0, 0.42, 0.297))
    sheet = Sheet(frame, schedule["observation_sha256"], schedule["brief_sha256"], FRAME_LAYERS)
    draw_border(sheet)
    draw_title_block(
        sheet,
        register,
        schedule["sheet_sha256"],
        discipline="MECHANICAL SERVICES",
        title=TITLE,
        page=page,
        pages=len(schedule["sheets"]["pages"]) + 1,
        scaled=False,
    )
    _notes(sheet)
    notes = []
    count = sum(group["count"] for group in sections)
    step = min(13, (TOP - 33 - 15 * len(sections)) / count)
    if step < 7:
        raise ValueError("Too many rows for the A3 schedule")
    y = TOP
    for section in sections:
        y = draw_table(sheet, y, section, schedule[section["key"]], step, notes)
    sheet.line((LEFT, y), (STRIP, y), "BSA-RULE")
    bar = _footer(sheet, page, notes)
    return sheet.spec(50, TITLE, register.drawing_no), bar, notes
