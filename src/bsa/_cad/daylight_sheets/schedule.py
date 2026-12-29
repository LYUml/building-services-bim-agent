"""Map foot schedules for numerical results and traceable extreme locations."""

from ..sheet_templates.grid import Grid


def _rows(sheet, headers, widths, records, title, source):
    if sum(widths) != 330 or len(records) != 3:
        raise ValueError("Incomplete daylight schedule")
    grid = Grid(sheet, 7, 80, widths, 3, step=10)
    y = grid.draw(title, headers)
    for i, values in enumerate(records):
        if len(values) != len(widths):
            raise ValueError("Inconsistent daylight columns")
        for j, text in enumerate(values):
            grid.cell(y, i, j, text, source=source, bold=j == 0, calculated=j > 0, h=2.25)


def stats(sheet, case):
    rows = []
    for label, key in (("Native", "native"), ("Coarse", "coarse_checked"), ("Refined", "refined")):
        result = case.report["statistics"][key]
        ratio = result["minimum_to_mean"]
        area = result["covered_m2"]
        rows.append(
            (
                label,
                str(result["points"]),
                f"{area:.3f}" if area is not None else "-",
                f"{result['minimum_lux']:.1f}",
                f"{result['mean_lux']:.2f}",
                f"{result['maximum_lux']:.1f}",
                f"{ratio:.3f}" if ratio is not None else "-",
                f"{result['daylight_factor_percent']:.2f}",
                result["weighting"].upper(),
            )
        )
    _rows(
        sheet,
        ("PASS", "POINTS", "AREA m2", "MIN lx", "MEAN lx", "MAX lx", "MIN / MEAN", "MEAN DF %", "WEIGHT"),
        (48, 25, 40, 36, 36, 36, 35, 37, 37),
        rows,
        "MEASURED ROOM    /    " + case.name + "    /    DAYLIGHT FACTOR USES THE STATED OUTDOOR REFERENCE",
        case.report_hash,
    )


def change(sheet, book, indices):
    rows = []
    for code, i in zip(("A", "B"), indices, strict=True):
        p, a, b, d, rev, span = book.differences[i]
        rows.append(
            (
                code,
                p.key,
                f"{1000 * p.xyz[0]:.1f}",
                f"{1000 * p.xyz[1]:.1f}",
                f"{a:.2f}",
                f"{b:.2f}",
                f"{d:+.2f}",
                f"{rev:+.2f}",
                f"{span:.2f}",
            )
        )
    delta = book.comparison["delta_lux"]
    a, b = (case.report["statistics"] for case in book.cases)
    variation = sum(abs(s["refined_reverse"]["mean_lux"] - s["refined"]["mean_lux"]) for s in (a, b))
    rows.append(
        (
            "MEAN",
            "Full grid",
            "-",
            "-",
            f"{a['refined']['mean_lux']:.2f}",
            f"{b['refined']['mean_lux']:.2f}",
            f"{delta['refined']:+.2f}",
            f"{delta['refined_reverse']:+.2f}",
            f"{variation:.2f}",
        )
    )
    _rows(
        sheet,
        ("REF", "SENSOR", "X mm", "Y mm", "BASE lx", "ALT lx", "CHANGE lx", "REVERSED lx", "ORDER SPREAD lx"),
        (26, 46, 32, 32, 36, 36, 38, 40, 44),
        rows,
        "FINE GRID    /    ALTERNATIVE MINUS BASELINE    /    ORDER SPREAD ADDS BOTH ABSOLUTE CHANGES AFTER REVERSAL",
        book.source,
    )
