"""Small plan locator drawn on dedicated annotation layers, always labelled NTS."""

from ..model_plan.page import fit
from ..sheet_templates.a3 import RIGHT, STRIP


def _outline(bounds):
    x0, y0, x1, y1 = bounds
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))


def draw(sheet, model, view, issues):
    t = sheet.text
    t(340, 284.6, "KEY PLAN", 2.55, bold=True)
    t(410, 284.6, "SHEET 1    /    NTS", 2, align="right")
    sheet.line((STRIP, 282), (RIGHT, 282))
    # Uniform reduction of sheet 1, with its orientation and the selected bounds.
    x0, y0, x1, y1 = fit(model).bounds
    unit = min(62 / max(x1 - x0, 0.01), 36 / max(y1 - y0, 0.01))

    def p(v):
        return (375 + unit * (v[0] - (x0 + x1) / 2), 258 + unit * (v[1] - (y0 + y1) / 2))

    if model.architecture:
        from ..model_plan.cut import visible

        for part in visible(model):
            if part.kind == "wall":
                sheet.path([p(v) for v in part.loops_m[0]], "A-KEY", part.uid, closed=True)
    for room in sorted(model.spaces, key=lambda r: r.uid):
        for ring in room.loops_m:
            sheet.path([p(v) for v in ring], "A-KEY", room.uid, closed=True)
    for e in sorted(model.elements, key=lambda e: e.uid):
        if e.role in ("duct", "flex_duct") and e.axis_m:
            points = [p(v) for v in e.axis_m]
            layer = "M-KEY" if e.uid in view["ducts"] else "A-KEY"
            if max(abs(x - points[0][0]) + abs(y - points[0][1]) for x, y in points) < 0.1:
                sheet.circle(points[0], 0.45, layer, e.uid)
            else:
                sheet.path(points, layer, e.uid)

    box = _outline(view["bounds_m"])
    a, b = p(box[0]), p(box[2])
    sheet.path(_outline((a[0] - 1.35, a[1] - 1.35, b[0] + 1.35, b[1] + 1.35)), "BSA-RULE", closed=True)
    grids = "   ".join(view["grids"]) or "SEE INLET SCHEDULE"
    if len(grids) > 31:
        grids = "SEE INLET SCHEDULE"
    sheet.fit_text(375, 232.5, "GRID    " + grids, 70, 2.1, align="center", bold=True, minimum=1.9)
    sheet.line((STRIP, 229), (RIGHT, 229), "BSA-RULE")
    t(340, 223.5, "DETAIL NOTES", 2.55, bold=True)
    sheet.line((STRIP, 221), (RIGHT, 221))
    n = sum(r["reason"] == "centreline_only" for r in issues)
    lines = (
        "REFER TO SHEET 1 FOR SYMBOLS.",
        "ONLY THE SELECTED RUNS ARE SHOWN.",
        "D TAGS REFER TO THE DUCT TABLE.",
        "T AND E TAGS FOLLOW THE PLAN.",
        "DIMENSIONS IN mm. DO NOT SCALE.",
        "DIMENSIONS PROJECT TERMINAL CENTRES.",
        "Z IS INLET LEVEL IN m ABOVE DATUM.",
        "L IS THE MODELLED RUN LENGTH.",
        "OUTLINES SHOW SPACE BOUNDARIES.",
        f"{n} RIGID RUNS SHOWN BY AXIS ONLY." if n else "FITTINGS AND SYMBOLS SCHEMATIC.",
    )
    for i, value in enumerate(lines):
        y = 216.2 - i * 4.9
        t(339.5, y, f"{i + 1}.", 1.9)
        sheet.fit_text(345, y, value, 66, 2.04, minimum=1.8)
