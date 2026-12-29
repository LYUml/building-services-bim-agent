"""Read the change in the mean alongside point, grid and ray checks."""

from ..sheet_templates.canvas import Frame
from ..sheet_templates.grid import Grid
from ..sheet_templates.views import strip
from .common import head

PASSES = (
    ("native", "Original sample", "Native", "Equal"),
    ("native_checked", "Matched original", "Checked", "Equal"),
    ("coarse", "Coarse grid", "Initial", "Area"),
    ("coarse_checked", "Matched coarse", "Checked", "Area"),
    ("refined", "Fine grid", "Checked", "Area"),
    ("refined_reverse", "Fine grid reversed", "Checked", "Area"),
)
CHECKS = (
    ("outside", "Exterior reference", False),
    ("native_resampling", "Original to checked rays", False),
    ("native_resampling", "Original to checked rays", True),
    ("ray_refinement", "Coarse grid ray settings", False),
    ("ray_refinement", "Coarse grid ray settings", True),
    ("spatial_refinement", "Coarse to fine grid", False),
    ("sample_order", "Fine grid point order", False),
    ("sample_order", "Fine grid point order", True),
)


def _write(grid, top, i, items, source, start):
    for j, text in enumerate(items):
        grid.cell(
            top,
            i,
            j,
            text,
            source=source,
            bold=j == 0 or text == "HOLD",
            calculated=j >= start and text != "-",
            h=2.32,
        )


def _passes(book, sheet):
    g = Grid(sheet, 7, 267, (72, 31, 30, 29, 41, 41, 43, 43), 6, step=10)
    y = g.draw(
        "A     /     MEAN HORIZONTAL ILLUMINANCE     /     ONE WORKPLANE",
        ("SAMPLE", "RAYS", "WEIGHT", "POINTS", "BASE lx", "ALT lx", "CHANGE lx", "CHANGE %"),
    )
    for i, (key, caption, rays, weight) in enumerate(PASSES):
        base = book.cases[0].report["statistics"][key]
        a = base["mean_lux"]
        alt = change = percent = "-"
        if book.comparison:
            b = book.cases[1].report["statistics"][key]["mean_lux"]
            alt, change = f"{b:.2f}", f"{b - a:+.2f}"
            if a > 0:
                percent = f"{(b / a - 1) * 100:+.2f}"
        _write(
            g,
            y,
            i,
            [caption, rays, weight, str(base["points"]), f"{a:.2f}", alt, change, percent],
            book.source,
            3,
        )


def _check(case, key, point, limit):
    if case is None:
        return ["-", "-", "-"]
    if key == "outside":
        ratio = case.report["exterior"]["relative_error"]
        sensor = "EXT"
    else:
        record = case.report["checks"][key]
        ratio = record["max_point_relative_change" if point else "mean_relative_change"]
        sensor = record["max_point_sensor"] if point else "-"
    return [f"{100 * ratio:.3f}", sensor, "HOLD" if ratio > limit else "WITHIN"]


def _limits(book, sheet):
    grid = Grid(sheet, 7, 191, (70, 29, 29, 33, 36, 33, 33, 36, 31), 8, step=10)
    y = grid.draw(
        "B     /     NUMERICAL CHECKS     /     MAXIMUM LOCAL CHANGE USES MATCHED SENSOR POSITIONS",
        ("CHECK", "BASIS", "LIMIT %", "BASE %", "POINT", "FINDING", "ALT %", "POINT", "FINDING"),
    )
    for i, (key, title, point) in enumerate(CHECKS):
        limit = book.settings["max_point_relative_change" if point else "max_mean_relative_change"]
        basis = "Local" if point else "Mean"
        if key == "outside":
            limit, basis = 0.005, "Sky"
        a = _check(book.cases[0], key, point, limit)
        b = _check(book.cases[1] if book.comparison else None, key, point, limit)
        _write(grid, y, i, [title, basis, f"{limit * 100:g}", *a, *b], book.source, 3)


def _verdict(book, sheet):
    sheet.line((7, 95), (337, 95), "BSA-RULE")
    sheet.text(10, 89.5, "C     /     REVIEW FINDINGS", 2.55, bold=True)
    sheet.line((7, 86.5), (337, 86.5), "BSA-RULE")
    if book.comparison:
        pair = book.comparison
        reasons = pair["reasons"]
        rows = [
            f"Fine grid change   {pair['delta_lux']['refined']:+.3f} lx     /     Sum of the observed ranges for both area-weighted cases   {pair['combined_observed_spread_lux']:.3f} lx.",
            "The direction of change varies across the tested passes or includes zero."
            if "mean_direction_not_consistent" in reasons
            else "The signed mean changes have the same direction across the tested passes.",
            "The fine-grid change lies within the combined observed variation."
            if "change_within_combined_observed_spread" in reasons
            else "The fine-grid change exceeds the combined observed variation.",
        ]
    else:
        rows = [
            "One room was assessed. No alternative was supplied.",
            "The original sample has equal point weights. Area weights apply to the clipped grids only.",
            "Review the actual sensor locations and area coverage before using the average.",
        ]
    rows.extend(
        [
            "A HOLD requires further investigation. A repeat calculation can reproduce the same sensitivity.",
            "The tests cover only the specified sky, grid, ray settings and point orders. They provide no statistical confidence bound.",
            "Check window and frame geometry, finishes, obstructions, actual task areas, glare and occupied hours before design use.",
        ]
    )
    for i, row in enumerate(rows):
        sheet.fit_text(
            12,
            79 - i * 7.5,
            row,
            319,
            2.5,
            source=book.source,
            bold=i == 0,
            calculated=i == 0 and bool(book.comparison),
        )


def draw(book, view):
    sheet = book.start(view, Frame(1, 0, 0, (0, 0, 0.42, 0.297)))
    head(sheet, book, "NUMERICAL CHECKS    /    " + book.settings["profile"].upper())
    _passes(book, sheet)
    _limits(book, sheet)
    _verdict(book, sheet)
    strip(
        sheet,
        264,
        "ASSUMPTIONS",
        [
            f"Overcast   /   {book.sky['diffuse_horizontal_lux']:,.0f} lx",
            "Template glass and reflectances.",
            "No added furniture or obstructions.",
            "See inputs.json and optics.json.",
        ],
    )
    strip(
        sheet,
        228,
        "HOW TO READ",
        [
            "Change is relative to the baseline.",
            "Each numerical check divides by",
            "the larger reading or 1 lx minimum.",
            "Sky error uses the stated reference.",
        ],
    )
    strip(sheet, 193, "TOLERANCES", ["Project test settings only.", "No statutory limits are implied."])
    return book.finish(view, sheet, "ANALYSIS RECORD     /     SEE DATA TABLES")
