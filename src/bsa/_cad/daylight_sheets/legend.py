"""Paper legend for fixed bands, located outside the scaled model view."""

from math import fsum

from shapely import box

from ..sheet_templates.views import rect
from . import bands, pattern


def draw(sheet, samples, delta, source):
    entries = bands.LEGEND if delta else bands.LIGHT
    sheet.line((275, 80), (275, 290), "BSA-RULE")
    sheet.text(279, 282, "CHANGE   /   lx" if delta else "ILLUMINANCE   /   lx", 2.8, bold=True)
    sheet.text(279, 275, "BAND", 2.0, bold=True)
    sheet.text(333, 275, "m2", 2.0, align="right", bold=True)
    sheet.line((279, 272.5), (333, 272.5))
    for i, band in enumerate(entries):
        y = 264 - (12.25 if delta else 15.4) * i
        corners = 279, y - 3.9, 291, y + 3.9
        pattern.stroke(sheet, box(*corners), band, source)
        if band == bands.SENSITIVE:
            pattern.cross(sheet, (285, y), source)
        rect(sheet, *corners, "BSA-GRID", source)
        sheet.fit_text(293, y - 1.1, band.title, 28, 2.08)
        area = fsum(p.area_m2 for p, selected in samples if selected == band)
        sheet.fit_text(333, y - 1.1, f"{area:.2f}", 11.4, 2.18, align="right", source=source, calculated=True)
    total = fsum(p.area_m2 for p, _ in samples)
    sheet.line((279, 146.5), (333, 146.5))
    sheet.text(279, 140, "TOTAL AREA", 2.28, bold=True)
    sheet.fit_text(
        333, 140, f"{total:.2f}", 21, 2.35, align="right", bold=True, source=source, calculated=True
    )
    lines = (
        (
            "* Absolute change in both runs.",
            "Crosses flag order sensitivity.",
            "Hatching shows changes above",
            "the combined order spread.",
            "Ticks mark alternative glass.",
            "Dashes mark prior glass.",
            "A and B mark raw extremes.",
        )
        if delta
        else (
            "Display bands only.",
            "Each circle is one sample.",
            "Hatching follows cell edges.",
            "No interpolation is applied.",
            "Ticks show net glass limits.",
            "Refer to cells.csv for the",
            "exact sensor coordinates.",
        )
    )
    sheet.text(279, 129.5, "PLAN KEY", 2.42, bold=True)
    for j, line in enumerate(lines):
        sheet.fit_text(279, 123.8 - j * 5.25, line, 53, 2.14)
