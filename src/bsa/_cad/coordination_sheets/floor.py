"""Registered architectural underlay and separate local and outdoor air systems."""

import shapely as sh
from bsa.sheet_templates.labels import Labels
from bsa.sheet_templates.views import rect

from . import projection
from .common import begin, close, label, sheet_number, state, table


def _symbols(sheet):
    x = 250
    sheet.line((x, 147), (329, 147), "BSA-RULE")
    sheet.text(x + 1, 141, "PLAN SYMBOLS", 2.4, bold=True)
    sheet.line((x, 138), (329, 138))
    for i, (name, layer) in enumerate(
        [
            ("Supply duct reserve", "M-OA-DUCT"),
            ("Connection at feed", "M-OA-BOX"),
            ("Supply air terminal", "M-RC-EQPM"),
            ("Return air terminal", "M-RC-EQPM"),
            ("Indoor unit allocation", "M-RC-EQPM"),
            ("Proposed wall passage", "M-CUT"),
            ("Measured building fabric", "A-WALL"),
        ]
    ):
        y = 131 - i * 10.6
        if i in (0, 6):
            for k in (-1, 1):
                sheet.line((252, y + k), (264, y + k), layer)
        else:
            w = 5 if i == 4 else 3
            rect(sheet, 258 - w, y - 3, 258 + w, y + 3, layer, None, dashed=layer == "M-CUT")
            if i == 1:
                sheet.circle((258, y), 1.65, layer)
            if i == 4:
                rect(sheet, 254, y - 2, 262, y + 2, layer, None)
            if i in (2, 3):
                sheet.line((255, y - 3), (261, y + 3), layer)
            if i == 2:
                sheet.line((255, y + 3), (261, y - 3), layer)
        sheet.text(270, y - 1.1, name, 2.18)
    sheet.line((250, 61), (329, 61), "BSA-RULE")
    sheet.text(251, 54, "ORIENTATION", 2.18, bold=True)


def draw(book, view):
    level = book.level
    bounds = (14, 43, 243, 263)
    window = sh.box(*bounds)
    f = projection.frame(level.profiles.values(), (128.5, 153), 212, 196)
    sheet = begin(book, view, "AIR SERVICES  /  FLOOR PLAN", frame=f, subtitle="COMBINED INSTALLATION")
    art = list(projection.fabric(sheet, level, window))
    art.extend(shape for _, shape in projection.equipment(sheet, level, window, detail=False))
    art.extend(projection.opening(sheet, level, p, window) for p in level.crossings)
    labels = Labels(sheet, art, region=bounds)
    links = []
    rows = []
    for i, (zone, c) in enumerate(sorted(level.circuits.items())):
        shape = projection.paper(f, level.profiles[c["room"]])
        uid = c["room"]
        x, y = shape.centroid.coords[0]
        if not labels.place(uid, (x, y), zone, h=2.45, room=shape, priority=True):
            raise ValueError("No clear zone label on floor plan " + zone)
        zone_key = next(v.key for v in book.views if v.zone == zone)
        links.append((zone_key, labels.placed[-1]["bounds_mm"]))
        oa = sum(r["flow_l_s"] for r in level.deliveries.values() if r["zone"] == zone)
        rows.append(
            (
                zone,
                f"{c['supply']['flow_l_s']:g}",
                f"{oa:g}" if oa else "-",
                state(level.access[zone]),
                zone_key,
            )
        )
    if len(rows) > 9:
        raise ValueError("Separate levels with more than nine circuits")
    sheet.line((246, 42), (246, 264), "BSA-RULE")
    y = table(
        sheet,
        250,
        263,
        (16, 14, 14, 19, 16),
        "01   /   AIR DUTIES  (L/s)",
        ("ZONE", "RC", "OA", "HAND", "SHT"),
        rows,
        8,
    )
    for i, r in enumerate(rows):
        links.append((r[-1], (250, y - 8 * (i + 1), 329, y - 8 * i)))
    sheet.text(251, 163, "L AND R FACE THE SUPPLY OUTLET.", 2.1, bold=True)
    sheet.text(251, 156, "A dash indicates no separate OA branch.", 2.13)
    _symbols(sheet)
    label(
        sheet,
        251,
        47,
        "See north arrow and register."
        if book.register.north_basis
        else "Model +Y up. True north unconfirmed.",
        77,
        2.18,
    )
    nearest = level.nearest
    sections = [
        (
            "COORDINATION",
            [
                "RC    Local recirculation only.",
                "OA    Separate outdoor air.",
                f"See {sheet_number(book, '102')} for OA branches.",
                f"See {sheet_number(book, '201')} for duct lengths.",
                "Select a zone for access details.",
            ],
        ),
        (
            "MINIMUM GAP",
            [
                nearest["supply"] + "   /   " + nearest["room_air"],
                f"Measured     {1000 * nearest['gap_m']:.2f} mm",
                f"Required      {level.clearance_m * 1000:g} mm",
                "Brackets and supports excluded.",
                "Hand check is independent.",
            ],
        ),
        (
            "ARCHITECTURE",
            [
                "Walls at the doorway level.",
                "Door traces are dashed.",
                "Verify lintels and ceiling height.",
                "Do not cut from this drawing.",
                "Coordinate fire protection.",
            ],
        ),
    ]
    return close(
        book,
        view,
        sheet,
        "01",
        "Combined services plan",
        "RC and OA use separate circuits.",
        sections,
        [*links, ("102", (338, 213, 411, 288))],
    )
