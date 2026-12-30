"""Numerical registers use the same IFC measurements as the plan views."""

from .common import begin, close, label, sheet_number, table


def _title(book, v):
    if v.kind == "passage":
        c = book.level.crossings[v.index]
        return v.title + "    /    " + c["duct"] + "    /    " + c["wall"]
    if v.kind == "access":
        c = book.level.circuits[v.zone]
        return v.title + "    /    " + c["indoor"]
    return v.title


def index(book, view):
    level = book.level
    sheet = begin(book, view, "VENTILATION  /  COMBINED SERVICES", subtitle="DRAWING REGISTER")
    links = []
    x0, x1 = 15, 173
    y = 262
    sheet.text(x0, y - 4, "SHEET", 2.3, bold=True)
    sheet.text(x0 + 27, y - 4, "CONTENTS", 2.3, bold=True)
    sheet.text(x1 - 1, y - 4, "PAGE", 2.3, bold=True, align="right")
    sheet.line((x0, y - 8), (x1, y - 8), "BSA-RULE")
    y -= 8
    step = min(13, 186 / len(book.views))
    for i, v in enumerate(book.views):
        baseline = y - step * 0.5 - 1.2
        sheet.text(x0, baseline, book.number(v), 2.6, bold=True)
        label(sheet, x0 + 27, baseline, _title(book, v), 112, 2.48)
        sheet.text(x1 - 1, baseline, str(i + 1), 2.45, align="right")
        sheet.line((x0, y - step), (x1, y - step))
        if i:
            links.append((v.key, (x0, y - step, x1, y)))
        y -= step
    sheet.text(15, 52, "READ WITH THE COORDINATION MODEL AND SCHEDULES", 2.45, bold=True)
    sheet.text(15, 44, "Select a row to open the sheet. Use the lower left caption to return.", 2.28)
    sheet.line((179, 41), (179, 263), "BSA-RULE")
    fixed = len(level.circuits)
    oa = sum(r["flow_l_s"] for r in level.deliveries.values())
    cells = [
        ("SUPPLY CONNECTIONS", len(level.sources), "no."),
        ("OUTDOOR AIR TERMINALS", len(level.deliveries), "no."),
        ("TOTAL OUTDOOR AIR", f"{oa:.2f}", "L/s"),
        ("SUPPLY STRAIGHTS", f"{sum(e.length_m for e in level.runs):.3f}", "m"),
        ("INDOOR RECIRCULATION", fixed, "circuits"),
        ("CONNECTED PORT PAIRS", sum(len(e.ports) for e in level.elements.values()) // 2, "pairs"),
        ("PROPOSED PASSAGES", len(level.crossings), "no."),
        ("SEPARATIONS CHECKED", len(level.gaps), "pairs"),
        ("MINIMUM SEPARATION", f"{1000 * level.nearest['gap_m']:.2f}", "mm"),
        ("REQUIRED SEPARATION", f"{1000 * level.clearance_m:g}", "mm"),
    ]
    table(sheet, 186, 263, (83, 34, 26), "01   /   MEASURED SCOPE", ("ITEM", "VALUE", "UNIT"), cells, 8.25)
    y = 154
    sheet.line((186, y), (329, y), "BSA-RULE")
    sheet.text(188, y - 6, "02   /   OPEN ITEMS", 2.55, bold=True)
    sheet.line((186, y - 9), (329, y - 9))
    if level.failures:
        sheet.text(188, 135, f"HOLD    /    {len(level.failures)} ITEMS", 3.8, bold=True, layer="M-HOLD")
        lines = list(level.failures[:4])
        if len(level.failures) > 4:
            lines.append("See review.json for the complete finding list.")
    else:
        sheet.text(188, 135, "FIELD REVIEW REQUIRED", 3.5, bold=True)
        lines = [
            "Measured service envelopes satisfy the stated gap.",
            "Both service hands fit the modelled ceiling panels.",
            "Confirm the installed hand, ceiling build-up and supports.",
            "Obtain structural and fire review before forming openings.",
        ]
    for i, line in enumerate(lines):
        label(sheet, 188, 125 - i * 7, line, 139, 2.4)
    sheet.line((186, 86), (329, 86), "BSA-RULE")
    sheet.text(188, 79, "03   /   SOURCE IDENTIFICATION", 2.55, bold=True)
    sheet.line((186, 76), (329, 76))
    label(sheet, 188, 68, "FRAME    " + level.model.frame, 139, 2.45)
    label(
        sheet,
        188,
        60,
        "STOREY    "
        + str(level.floor)
        + "     /     "
        + str(len(level.model.architecture))
        + " SURVEY PARTS",
        139,
        2.45,
    )
    sheet.text(188, 51, "COMBINED IFC    /    SHA-256", 2.25, bold=True)
    label(sheet, 188, 44, book.source, 139, 2.1)
    return close(
        book,
        view,
        sheet,
        "00",
        "Coordination register",
        "Select an entry for the corresponding view.",
        [
            (
                "GENERAL NOTES",
                [
                    "All drawings refer to one storey.",
                    "OA is outside air supply.",
                    "RC is local recirculation.",
                    "Do not add RC to the OA demand.",
                    "Dimensions take precedence.",
                ],
            ),
            (
                "GEOMETRY",
                [
                    "Use the project frame and levels.",
                    "Check all dimensions on site.",
                    "Duct bores set the air section.",
                    "Outside reserves include allowance.",
                    "Box marks identify allocations.",
                ],
            ),
            (
                "ISSUE LIMITS",
                [
                    "Confirm actual fan and intake.",
                    "Coordinate cables and other trades.",
                    "Refer fire stops to the specialist.",
                    "Wall proposals remain uncut.",
                    "Check access before release.",
                ],
            ),
        ],
        links,
    )


def runs(book, view):
    level = book.level
    sheet = begin(book, view, "OUTDOOR AIR  /  DUCT REGISTER", subtitle="LEVELS IN MODEL COORDINATES")
    active = level.runs[view.index * 15 : (view.index + 1) * 15]
    passages = {c["duct"]: f"P{i + 1:02d}" for i, c in enumerate(level.crossings)}
    rows = []
    for e in active:
        ports = {p.direction: p for p in e.ports}
        points = e.axis_m
        rows.append(
            (
                e.uid,
                ports["in"].peers[0][0],
                ports["out"].peers[0][0],
                f"{e.flow_l_s:g}",
                f"{1000 * ports['in'].size_m[0]:g}",
                f"{points[0][2]:.3f}",
                f"{1000 * e.length_m:.1f}",
                passages.get(e.uid, "-"),
            )
        )
    top = table(
        sheet,
        15,
        263,
        (44, 60, 60, 27, 31, 33, 34, 25),
        "01   /   STRAIGHT SEGMENTS    -    FROM INLET FACE TO OUTLET FACE",
        ("DUCT", "FROM", "TO", "L/s", "BORE mm", "AXIS m", "LENGTH mm", "CUT"),
        rows,
        8.0,
    )
    links = [("102", (15, top - 8 * len(rows), 296, top))]
    for i, row in enumerate(rows):
        key = row[-1]
        if key != "-":
            links.append((str(300 + int(key[1:])), (305, top - 8 * i - 8, 329, top - 8 * i)))
    bottom = min(157, top - 8 * len(rows) - 9)
    terminals = []
    for k, r in sorted(level.deliveries.items()):
        e = level.elements[k]
        x, y, z = e.origin_m
        terminals.append((k, r["source"], r["zone"], f"{e.flow_l_s:g}", f"{x:.4f}", f"{y:.4f}", f"{z:.4f}"))
    if len(terminals) > 6:
        raise ValueError("Supply register supports up to six served rooms per issue")
    table(
        sheet,
        15,
        bottom,
        (36, 38, 44, 37, 53, 53, 53),
        "02   /   TERMINAL COORDINATES    -    CENTRE OF RESERVED CONNECTION",
        ("MARK", "FEED", "ZONE", "L/s", "X m", "Y m", "Z m"),
        terminals,
        8,
    )
    sheet.line((15, 54), (329, 54), "BSA-RULE")
    label(
        sheet,
        15,
        45,
        "TOTAL STRAIGHT LENGTH    " + f"{sum(a.length_m for a in level.runs):.3f} m",
        110,
        2.65,
        bold=True,
    )
    label(sheet, 134, 45, "Nominal checks only. Add fitting and connection allowances separately.", 193, 2.28)
    return close(
        book,
        view,
        sheet,
        "02",
        "Air distribution register",
        "Rows refer to the measured OA plan.",
        [
            (
                "REFERENCES",
                [
                    "Plan   " + sheet_number(book, "102"),
                    "Read the measured lengths in mm.",
                    "Dimensions exclude joint reserves.",
                    "Refer cuts to their detail number.",
                    "Check fitting allowances on site.",
                ],
            ),
            (
                "FLOW AND SIZE",
                [
                    "All air quantities in L/s.",
                    "Bore means air passage diameter.",
                    f"Outer reserve   {level.outer_m * 1000:g} mm.",
                    f"Service gap   {level.clearance_m * 1000:g} mm.",
                    "Confirm insulation before issue.",
                ],
            ),
            (
                "CONNECTIONS",
                [
                    "Source boxes mark spigots only.",
                    "Terminal boxes reserve interfaces.",
                    "Actual casing dimensions pending.",
                    "Coordinate supports and access.",
                    "No fabrication lengths issued.",
                ],
            ),
        ],
        links,
    )
