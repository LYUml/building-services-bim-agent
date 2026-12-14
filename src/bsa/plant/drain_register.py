"""Equipment sizing in L/h, separate from estimated production and site evidence."""

from . import bank_sheet


def pages(data):
    for i in range(0, len(data["branches"]), 27):
        yield data["branches"][i : i + 27]


def values(row):
    return [
        row["source"],
        row["receiver"],
        "%.1f" % row["nominal_mm"],
        "%.1f" % row["bore_mm"],
        "%.2f" % (100 * row["minimum_actual"]),
        "%.2f" % (100 * row["minimum_grade"]),
        "%.1f" % (1000 * row["drop_m"]),
        "%.4f" % row["manning_n"],
        "TBC" if row["estimate_lph"] is None else "%.3f" % row["estimate_lph"],
        "%.3f" % row["test_lph"],
        "%.3f" % row["sizing_lph"],
        "%.2f" % row["capacity_lph"],
        "OK" if row["system_available"] else "TBC",
    ]


def drawings(data):
    from reportlab.pdfbase.pdfmetrics import stringWidth

    header = dict(
        source="Reopened model    /    RVT    " + data["model_sha256"][:20],
        credit="Design duties    /    " + data["design_sha256"][:20],
        label="HVAC    /    GRAVITY DRAINAGE",
        units="Dimensions in mm    /    Flows in L/h",
        note="Confirm trap, air break, icing protection and downstream waste connection before installation.",
    )
    for i, branches in enumerate(pages(data)):
        page = bank_sheet.Page(
            header,
            "M-%03d" % (710 + i),
            "Condensate drainage and sizing flows",
            1,
            (0, 0),
            register=True,
        )
        page.text(
            14,
            538,
            "Design model    /    Dimensions in mm    /    Flows in L/h    /    Grade in percent    /    Check individual sources against the equipment schedule",
            3.7,
        )
        page.text(14, 513, "01    Gravity branches", 6, True)
        page.text(
            200,
            514,
            "Sizing includes the project test flow. Estimated condensate excludes unknown intermittent loads. TBC indicates missing evidence.",
            3.6,
        )
        labels = [
            "SOURCE",
            "RECEIVER",
            "DN",
            "BORE",
            "GRADE %",
            "MIN %",
            "DROP",
            "n",
            "ESTIMATE",
            "TEST",
            "SIZING",
            "CAPACITY",
            "TOTAL",
        ]
        cols = [0, 91, 188, 230, 273, 322, 367, 418, 462, 526, 590, 656, 733]
        rows = [values(r) for r in branches]
        for row in rows:
            for cell, x, x2 in zip(row, cols, cols[1:] + [804], strict=True):
                if (
                    not cell.isascii()
                    or stringWidth(cell, "Helvetica-Bold", 4.1) > x2 - x - 4
                ):
                    raise ValueError("Check drain register column width for " + cell)
        page.table(14, 494, 804, cols, labels, rows, pitch=13)
        page.line(6, 123, 830, 123)
        page.text(14, 103, "02    Basis and open items", 5, True)
        page.text(
            159,
            104,
            "Grade is the shallowest model fall including fitting chords. Capacity uses the required minimum grade, assumed bore and Manning n, half full.",
            3.7,
        )
        page.text(
            159,
            87,
            "Total refers to the Revit system calculation. Flow values at individual outlets, pipes and receiving ports are checked separately.",
            3.7,
        )
        page.text(
            159,
            70,
            f"Whole model    /    Missing load estimates    {len(data['missing_loads'])}    /    Unavailable system totals    {len(data['unavailable_totals'])}    /    Verify discharge rates and field conditions.",
            3.7,
        )
        yield page.doc


def report(sheet, data, branches, number, count, text, rect):
    from .air_report import INK, MUTED, ACCENT

    rect(0, 826, 595, 16, ACCENT)
    text(36, 796, "MECHANICAL    /    DRAINAGE", 9, ACCENT, True)
    text(
        559,
        796,
        f"DESIGN REVIEW      {number:02d} / {count:02d}",
        9,
        MUTED,
        True,
        right=True,
    )
    text(36, 756, "Condensate drainage", 21, INK, True)
    text(
        36,
        734,
        "Sizing flows in L/h include the project test duty. TBC indicates missing evidence.",
        10,
        MUTED,
    )
    rect(36, 683, 523, 33, "#EEF4F5")
    text(
        45,
        696,
        f"Whole model      /      {len(data['branches'])} branches      /      {len(data['missing_loads'])} loads pending      /      {len(data['unavailable_totals'])} system totals unavailable",
        10,
        INK,
        True,
    )
    cols = (36, 120, 236, 286, 344, 399, 451, 508, 558)
    labels = [
        "Source",
        "Receiver",
        "Bore mm",
        "Fall %",
        "Est.",
        "Test",
        "Sizing",
        "Capacity",
        "Total",
    ]

    def write(y, row, bold):
        for j, (x, s) in enumerate(zip(cols, row, strict=True)):
            width = (
                cols[j + 1] - x - 4
                if j < 2
                else x - (197 if j == 2 else cols[j - 1]) - 3
            )
            if j == 1:
                width = 74
            text(x, y, s, 8.2, ACCENT if bold else INK, bold, right=j >= 2, width=width)

    write(663, labels, True)
    for i, row in enumerate(branches):
        y = 645 - 15 * i
        vals = values(row)
        if i % 2 == 0:
            rect(34, y - 3, 528, 14, "#F2F6F6")
        write(y, [vals[n] for n in (0, 1, 3, 4, 8, 9, 10, 11, 12)], False)
    rect(36, 236, 523, 0.7, "#CEDADD")
    text(36, 216, "Assumptions and checks", 12, INK, True)
    for j, s in enumerate(
        [
            "Fall is the shallowest local gradient, including fitting chords. Half-full capacity uses the stated minimum",
            "grade and assumed bore and roughness. Confirm actual dimensions, intermittent discharge and icing.",
            "Total records whether Revit returned a matching system flow. Separate checks cover every branch port.",
            "Verify traps, air gaps, vents and downstream drainage. See drainage.json for the project basis and loads.",
        ]
    ):
        text(36, 198 - j * 14, s, 9, MUTED)
    for j, (key, title) in enumerate(
        [("model", "RVT"), ("design", "Design"), ("capture", "Capture")]
    ):
        text(36, 117 - j * 15, title, 8, MUTED, True)
        text(107, 117 - j * 15, data[key + "_sha256"], 8, MUTED, width=445)
    rect(36, 64, 523, 0.8, ACCENT)
    text(36, 43, "DESIGN ESTIMATE    /    FIELD VERIFICATION REQUIRED", 8, ACCENT, True)
    sheet.showPage()
