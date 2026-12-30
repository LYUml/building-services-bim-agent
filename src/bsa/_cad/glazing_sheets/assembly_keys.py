"""Paper-space keys for the opaque layer register. Symbol width carries no dimensions."""

from ..sheet_templates.views import arrow, rect

NAMES = {"exterior_wall": "EXTERNAL WALLS", "roof": "ROOF", "floor": "GROUND SLAB"}


def _pattern(sheet, left, bottom, width, height, flip, source):
    # Clip each line to its own strip. Alternate direction at interfaces.
    x = -height + 3.0
    while x < width - 0.05:
        lo, hi = max(0, -x), min(height, width - x)
        a = bottom + (height - lo if flip else lo)
        b = bottom + (height - hi if flip else hi)
        sheet.line((left + x + lo, a), (left + x + hi, b), "A-SYMB", source)
        x += 3.0


def _key(sheet, cx, row, source):
    sheet.text(
        cx,
        268,
        row["mark"] + "    /    " + NAMES[row["role"]],
        2.9,
        "A-NOTE",
        source,
        bold=True,
        align="center",
    )
    n = row["layers"]
    w = 50 / n
    left = cx - 25
    for i in range(n):
        x = left + i * w
        sheet.text(x + w / 2, 259, str(i + 1), 2.2, "E-DATA", source, align="center", bold=True)
        _pattern(sheet, x, 234, w, 21, i % 2, source)
        if i:
            sheet.line((x, 234), (x, 255), "A-WALL", source)
    rect(sheet, left, 234, left + 50, 255, "A-WALL", source)
    for x, text in ((cx - 40, "GROUND" if row["role"] == "floor" else "OUTSIDE"), (cx + 40, "ROOM")):
        sheet.text(x, 247, text, 2.2, "A-NOTE", source, align="center", bold=True)
        arrow(sheet, (x - 9, 243), (x + 9, 243), "A-SYMB", source)
    sheet.text(
        cx,
        225,
        f"R    {row['resistance_m2k_w']:.3f}  m2 K/W     /     {row['thickness_m'] * 1000:.1f} mm",
        2.45,
        "E-DATA",
        source,
        align="center",
        bold=True,
        calculated=True,
    )


def assembly_keys(sheet, assemblies, source, *, continued):
    sheet.text(10, 281, "LAYER SEQUENCE    /    OUTSIDE TO INSIDE", 3.05, "A-NOTE", source, bold=True)
    sheet.text(124, 281, "SCHEMATIC     /     EQUAL SYMBOL WIDTHS     /     NTS", 2.3, "A-NOTE", source)
    sheet.line((7, 276), (274 if continued else 337, 276), "BSA-RULE")
    for i, row in enumerate(assemblies):
        if i:
            x = 7 + 110 * i
            sheet.line((x, 220), (x, 274), "BSA-GRID")
        _key(sheet, 62 + 110 * i, row, source)
