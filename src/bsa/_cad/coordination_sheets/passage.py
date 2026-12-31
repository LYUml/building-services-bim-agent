"""Dimensioned true-length details at the remeasured wall intervals."""

from math import dist

import shapely as sh
from bsa.sheet_templates.canvas import Frame, text_width
from bsa.sheet_templates.views import arrow, rect
from shapely.affinity import affine_transform

from .common import begin, close, label, sheet_number, table
from .details import caption, hatch, run
from .projection import strokes


def _local(c, origin, k):
    a, b = c["entry_m"], c["exit_m"]
    length = dist(a, b)
    u, v = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    x, y = (b[0] + a[0]) / 2, (b[1] + a[1]) / 2
    x0, y0 = origin
    return (u * k, v * k, -v * k, u * k, x0 - (u * x + v * y) * k, y0 - (-v * x + u * y) * k)


def _layout(c):
    # Do not infer a lintel or a beam from a gross surveyed wall.
    z = c["entry_m"][2]
    for scale in (10, 20, 25, 50):
        k = 1000 / scale
        if (
            c["thickness_on_axis_m"] * k <= 53
            and c["reserved_width_m"] * k <= 43
            and (z - c["door_head_m"]) * k < 47
            and (c["wall_top_m"] - z) * k < 42
        ):
            return scale
    raise ValueError("Choose a larger wall section view")


def _chain(sheet, right, bottom, low, high, top, door, duct, wall):
    """Show the complete vertical chain, including tight or flush reservations."""
    spans = ((bottom, low, door), (low, high, duct), (high, top, wall))
    values = [f"{(b - a) * sheet.frame.scale:z.1f}" for a, b, _ in spans]
    if all(b - a > text_width(v, 2.35) + 2 for (a, b, _), v in zip(spans, values, strict=True)):
        for a, b, source in spans:
            sheet.dim((right, a), (right, b), right - 298, decimals=1, source=source)
    else:
        # Do not draw coincident ticks or force a label through its extension lines.
        head, reserve, above = values
        note = f"HEAD GAP   {head}    /    RESERVE   {reserve}    /    TOP GAP   {above}"
        label(sheet, 181, 128, note, 146, 2.4, source=duct)
    sheet.dim((right, bottom), (right, top), right - 316, decimals=1, source=wall)


def draw(book, view):
    level = book.level
    c = level.crossings[view.index]
    tag = f"P{view.index + 1:02d}"
    uid = c["duct"]
    e = level.elements[uid]
    ref = c["wall_part"]
    door = c["door_part"]
    scale = _layout(c)
    frame = Frame(scale, 0, 0, (0, 0, 0.42 * scale, 0.297 * scale))
    sheet = begin(
        book, view, "WALL PASSAGE  /  " + tag, frame=frame, subtitle="PROPOSAL ONLY   /   NO CUT FORMED"
    )
    y = 183
    x1, x2 = 90, 254
    k = 1000 / scale
    r = level.outer_m * k / 2
    bore = e.ports[0].size_m[0] * k / 2
    edge = c["reserved_width_m"] * k / 2
    half = c["thickness_on_axis_m"] * k / 2
    z = c["entry_m"][2]
    before = dist(e.axis_m[0], c["entry_m"]) * k
    after = dist(e.axis_m[1], c["exit_m"]) * k
    # The slice ends before another joint or at the limits of the detail window.
    a, b = -half - min(34 - half, before), half + min(34 - half, after)
    parts = {p.uid: p for p in level.geometry.fabric}
    rotated = _local(c, (x1, y), k)
    wall = affine_transform(parts[ref].footprint, rotated)
    lower = affine_transform(parts[door].footprint, rotated)
    clip = sh.box(x1 - 68, y - 50, x1 + 68, y + 30)
    sheet.line((172, 114), (172, 263))
    caption(
        sheet,
        16,
        254,
        "A",
        "PLAN AT DUCT CENTRE",
        "Looking down. Longitudinal axis runs from inlet to outlet.",
    )
    caption(
        sheet,
        181,
        254,
        "B",
        "LONGITUDINAL SECTION",
        "Relative levels use the model datum. Refer to opening below.",
    )
    hatch(sheet, wall.intersection(clip), ref)
    list(strokes(sheet, wall.boundary, "A-SECTION", ref, clip))
    list(strokes(sheet, lower.boundary, "A-DOOR", door, clip, dashed=True))
    run(sheet, x1 + a, x1 + b, y, r, bore, uid)
    arrow(sheet, (x1 - 61, y - r - 8), (x1 - 38, y - r - 8), "M-AIR", uid, 2.7)
    sheet.text(x1 - 61, y - r - 14, "FLOW", 2.2, bold=True, source=uid)
    envelope = wall.intersection(sh.box(x1 + a, y - edge, x1 + b, y + edge))
    list(strokes(sheet, envelope.boundary, "M-CUT", uid, clip, dashed=True))
    sheet.dim((x1 + half, y - edge), (x1 + half, y + edge), -44, decimals=1, source=uid)
    sheet.dim((x1 - half, y + 30), (x1 + half, y + 30), 11, decimals=1, source=ref)
    label(
        sheet,
        16,
        119,
        "WALL   " + c["wall"] + "    /    DOOR BELOW   " + c["opening_below"],
        145,
        2.4,
        bold=True,
        source=ref,
    )
    bottom = y - (z - c["door_head_m"]) * k
    top = y + (c["wall_top_m"] - z) * k
    left, right = x2 - half, x2 + half
    hatch(sheet, sh.box(left, bottom, right, top), ref)
    rect(sheet, left, bottom, right, top, "A-SECTION", ref)
    for ordinate, text in ((top, "WALL TOP"), (bottom, "DOOR HEAD")):
        sheet.line((x2 - 69, ordinate), (x2 + 65, ordinate), "A-LEVEL", ref)
        height = z + (ordinate - y) / k
        sheet.text(x2 - 69, ordinate + 2, f"{text}   {height:+.3f}", 2.15, source=ref)
        sheet.path([(x2 - 30, ordinate + 3), (x2 - 27, ordinate), (x2 - 24, ordinate + 3)], "A-LEVEL", ref)
    run(sheet, x2 + a, x2 + b, y, r, bore, uid)
    rect(sheet, left, y - edge, right, y + edge, "M-CUT", uid, dashed=True)
    _chain(sheet, right, bottom, y - edge, y + edge, top, door, uid, ref)
    label(sheet, 181, 119, f"DUCT   {uid}    /    CENTRE LEVEL   {z:+.3f} m", 146, 2.4, bold=True, source=uid)
    table(
        sheet,
        15,
        107,
        (46, 40, 45, 48, 42, 45, 48),
        "01   /   SETTING OUT    -    GLOBAL COORDINATES AT THE TWO MEASURED WALL FACES",
        ("POSITION", "WALL", "DOOR", "X  m", "Y  m", "Z  m", "RESERVE  mm"),
        [
            (
                where,
                c["wall"],
                c["opening_below"],
                *(f"{v:.4f}" for v in c[key]),
                f"{c['reserved_width_m'] * 1000:g}",
            )
            for where, key in (("ENTRY", "entry_m"), ("EXIT", "exit_m"))
        ],
        8,
    )
    label(sheet, 15, 62, "DOOR PROJECTION", 56, 2.4, bold=True)
    label(
        sheet,
        74,
        62,
        f"Centred strip   {c['measured_width_m'] * 1000:.1f} mm     /     Reserved   {c['reserved_width_m'] * 1000:g} mm     /     Check the actual jambs and lintel before setting out.",
        253,
        2.3,
        source=door,
    )
    sheet.line((15, 55), (329, 55), "BSA-RULE")
    label(
        sheet,
        15,
        46,
        "HATCHING INDICATES THE EXISTING GROSS WALL. THE DASHED BOX SHOWS PROPOSED SPACE ONLY.",
        312,
        2.5,
        bold=True,
    )
    return close(
        book,
        view,
        sheet,
        tag,
        "Wall passage detail",
        "Measured wall. Approval still required.",
        [
            (
                "PASSAGE  /  " + tag,
                [
                    f"Duct   {uid}",
                    f"Wall   {c['wall']}",
                    f"Opening below   {c['opening_below']}",
                    f"Flow   {e.flow_l_s:g} L/s",
                    "Plan   " + sheet_number(book, "102"),
                ],
            ),
            (
                "RESERVATIONS",
                [
                    f"Air bore   {bore * 2000 / k:g} mm",
                    f"Outer allowance   {r * 2000 / k:g} mm",
                    f"Service gap   {1000 * level.clearance_m:g} mm",
                    f"Proposed width   {2 * edge * scale:g} mm",
                    "Confirm fire stopping separately.",
                ],
            ),
            (
                "PRECONDITIONS",
                [
                    "Locate concealed services.",
                    "Check structural capacity.",
                    "Verify lintel depth and reinforcement.",
                    "Obtain written opening approval.",
                    "Do not infer a clear ceiling void.",
                ],
            ),
        ],
        [("102", (338, 249, 412, 289))],
    )
