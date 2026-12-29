"""Apply the shared engineering border to a single air distribution plan."""

from ..sheet_templates import draw_border, draw_title_block
from .interfaces import indicator
from .symbols import symbol
from .tables import STATE, quantity, tables

TITLE = "AIR DISTRIBUTION PLAN"


def _legend(sheet, floor, cut=None, glazing=None):
    t = sheet.text
    t(339.5, 284.5, "LEGEND", 2.65, bold=True)
    sheet.line((337, 282), (413, 282))
    rows = [
        ("AIR TERMINAL", "terminal"),
        ("EQUIPMENT LOCATION", "equipment"),
        ("SAD    SUPPLY AIR DUCT", "M-SAD"),
        ("RAD    RETURN AIR DUCT", "M-RAD"),
        ("EAD    EXHAUST AIR DUCT", "M-EAD"),
        ("FLEXIBLE DUCT", "M-FLEX"),
        ("CONNECTOR / CENTRELINE", "M-SEGMENT"),
        ("OPEN PORT", "open"),
        ("UNRESOLVED INTERFACE", "pending"),
        ("JOINT FAULT", "fail"),
    ]
    if cut:
        rows.extend([("DOOR OPENING", "door"), ("WINDOW OPENING", "window")])
    elif floor and floor["openings"]:
        rows.extend([("DOOR   /   NOMINAL WIDTH", "door"), ("WINDOW   /   NOMINAL WIDTH", "window")])
    if glazing:
        rows.append(("NET GLASS   /   ALL HEIGHTS", "glass"))
    # Keep a gap between the two larger point symbols at the head of the key.
    step = 49 / (len(rows) - 2)
    for i, (label, key) in enumerate(rows):
        y = 278 if i == 0 else 272 - step * (i - 1)
        centre = (346, y)
        if key in ("door", "window"):
            from .architecture import symbol as opening

            opening(sheet, centre, (1, 0), 10, key)
        elif key == "glass":
            from ..glass_marks import mark

            mark(sheet, (341, y), (351, y), None)
        elif i < 2:
            symbol(sheet, centre, key == "terminal")
        elif i < 5:
            for offset in (-0.8, 0.8):
                sheet.line((340, y + offset), (352, y + offset), key)
        elif i < 7:
            sheet.line((340, y), (352, y), key)
            if i == 6:
                sheet.circle(centre, 0.55, key)
        else:
            indicator(sheet, centre, key)
        t(356, y - 0.85, label, 2.05)


def _notes(sheet, schedule, geometry, review, counts):
    sheet.line((337, 219), (413, 219), "BSA-RULE")
    sheet.text(339.5, 213.8, "GENERAL NOTES", 2.55, bold=True)
    sheet.line((337, 211.5), (413, 211.5))
    checked = sum(r["status"] != "unscoped" for r in schedule["terminals"])
    centre = sum(r["reason"] == "centreline_only" for r in geometry["issues"])
    entries = len(schedule["terminals"])
    coverage = f"{checked} OF {entries} TERMINALS SCHEDULED." if review else "DESIGN DUTIES NOT PROVIDED."
    circuits = schedule.get("room_circuits")
    if circuits and {r["supply"] for r in circuits} == {
        r["uid"] for r in schedule["terminals"] if r["status"] != "unscoped"
    }:
        coverage = "TARGET FLOWS APPLY TO SUPPLY ONLY."
    note = f"{centre} DUCTS SHOWN BY AXIS ONLY." if centre else "REFER TO THE MODEL SCHEDULE."
    cut = schedule.get("architectural_cut")
    nominal = bool(cut or schedule.get("floor", {}).get("openings"))
    if any(row.get("box") for group in ("terminals", "equipment") for row in schedule[group]):
        note = "DEVICE BOXES ARE SPACE ALLOWANCES."
    lines = (
        "DIMENSIONS IN mm. DO NOT SCALE.",
        "Z IN m ABOVE PROJECT DATUM.",
        "AIR QUANTITIES IN L/s.",
        (
            f"WALL CUT AT {cut['above_floor_m']:.2f} m ABOVE FLOOR."
            if cut
            else "OUTLINES SHOW SPACE BOUNDARIES."
        ),
        "FITTINGS AND OPENINGS SCHEMATIC." if nominal else "FITTINGS AND SYMBOLS SCHEMATIC.",
        coverage,
        f"{len(counts['open_ports'])} OPEN PORTS IN SOURCE MODEL.",
        note,
    )
    for i, line in enumerate(lines):
        y = 207 - 4.88 * i
        sheet.text(339.5, y, str(i + 1) + ".", 2.0)
        sheet.fit_text(345, y, line, 66, 2.05, minimum=1.88)


def graphic_scale(sheet):
    scale = sheet.frame.scale
    length = next(v for v in (50000, 20000, 10000, 5000, 2000, 1000, 500, 200, 100) if v / scale <= 54)
    a, b = (270.0, 82.0), (270.0 + length / scale, 82.0)
    for f in (0, 0.5, 1):
        x = a[0] + length * f / scale
        sheet.line((x, 80.5), (x, 83.5), "BSA-INK")
        sheet.text(x, 85.5, quantity(length * f / 1000), 2.05, align="center")
    sheet.line(a, b, "BSA-RULE")
    sheet.text(270, 91.3, "GRAPHIC SCALE (m)", 2.05, bold=True)
    return length, (a, b)


def _view(sheet, review, geometry, floor):
    sheet.circle((21, 86), 6, "BSA-RULE")
    sheet.text(21, 84.5, "1", 3.3, align="center", bold=True)
    sheet.line((27, 86), (98, 86), "BSA-RULE")
    sheet.text(30, 88, TITLE, 3.1, bold=True)
    sheet.text(30, 81, "SCALE  1:" + str(sheet.frame.scale), 2.25)
    sheet.text(128, 89, "BRANCH REVIEW", 2.3, bold=True)
    if review:
        for x, label, key in (
            (128, "DUTIES", "duties"),
            (163, "LINKS", "connectivity"),
            (195, "GEOMETRY", "geometry"),
        ):
            state = STATE[review["checks"][key]]
            sheet.text(x, 83, label + "   " + state, 2.15, bold=state != "OK")
    else:
        sheet.text(128, 83, "NO DESIGN SCHEDULE", 2.15)
    if floor:
        from .architecture import level_note

        message = level_note(floor)
        sheet.fit_text(128, 78, message, 111, 2.0, minimum=1.87, bold=message.startswith("CHECK"))
    elif geometry["issues"]:
        sheet.text(128, 78, str(len(geometry["issues"])) + " PLAN NOTES IN THE MODEL SCHEDULE.", 1.87)


def decorate(sheet, schedule, geometry, review, counts, register, source, *, pages=1):
    draw_border(sheet)
    tables(sheet, schedule, geometry, review)
    _legend(sheet, schedule.get("floor"), schedule.get("architectural_cut"), schedule.get("net_glazing"))
    _notes(sheet, schedule, geometry, review, counts)
    draw_title_block(sheet, register, source, discipline="MECHANICAL SERVICES", title=TITLE, pages=pages)
    _view(sheet, review, geometry, schedule.get("floor"))
    if pages > 1:
        message = "SCHEDULE ON SHEET 2" if pages == 2 else f"SCHEDULES ON SHEETS 2 - {pages}"
        if schedule.get("details"):
            first = schedule["details"][0]["page"]
            tables_end = "2" if first == 3 else f"2 - {first - 1}"
            views = str(first) if first == pages else f"{first} - {pages}"
            message = f"SCHEDULES   {tables_end}    /    DETAILS   {views}"
        sheet.fit_text(30, 77, message, 79, 1.92, minimum=1.85, bold=True)
    return graphic_scale(sheet)
