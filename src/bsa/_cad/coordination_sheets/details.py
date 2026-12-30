"""Symbol conventions for local section and access details."""

import shapely as sh
from bsa.sheet_templates.views import dash


def hatch(sheet, shape, source, layer="A-PATT", pitch=3):
    if shape.is_empty:
        return
    x, y, u, v = shape.bounds
    k = x - v
    while k <= u - y:
        line = sh.LineString([(k + y, y), (k + v, v)]).intersection(shape)
        for piece in sh.get_parts(line):
            if piece.geom_type == "LineString" and piece.length > 0.2:
                sheet.line(piece.coords[0], piece.coords[-1], layer, source)
        k += pitch


def caption(sheet, x, y, key, title, note, width=144):
    sheet.circle((x + 6, y), 5.3, "BSA-RULE")
    sheet.text(x + 6, y - 1.28, key, 2.85, align="center", bold=True)
    sheet.line((x + 11.3, y), (x + width, y), "BSA-RULE")
    sheet.fit_text(x + 14, y + 2.2, title, width - 15, 2.75, bold=True)
    sheet.fit_text(x + 14, y - 4.7, note, width - 15, 2.05)


def run(sheet, start, end, y, reserve, bore, source):
    for k in (-1, 1):
        sheet.line((start, y + reserve * k), (end, y + reserve * k), "M-OA-DUCT", source)
        if reserve - bore > 0.03:
            dash(sheet, (start, y + bore * k), (end, y + bore * k), "M-OA-IN", source, pitch=3.8)
    dash(sheet, (start - 3, y), (end + 3, y), "M-AXIS", source, pitch=6)
    for x in (start, end):
        sheet.path(
            [
                (x, y - reserve),
                (x, y - 3),
                (x - 1.25, y + 1.5),
                (x + 1.25, y - 1.5),
                (x, y + 3),
                (x, y + reserve),
            ],
            "M-AXIS",
            source,
        )
