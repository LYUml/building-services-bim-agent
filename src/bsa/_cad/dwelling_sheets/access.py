"""To-scale plan of one service hand, with measured branch lengths and both access checks."""

from ..sheet_templates.canvas import Frame
from ..sheet_templates.grid import Grid
from . import locator
from .common import arrow, dash, finish, rect, start, strip

ORIGIN = (172, 133)


def _label(sheet, x, y, value, source):
    sheet.fit_text(x, y, value, 65, 2.35, align="center", source=source, bold=True)


def _terminals(sheet, room):
    p = sheet.frame.paper
    for key in ("intake", "outlet"):
        end = room.view["items"][key]
        src = end["uid"]
        cx, cy = p((end["centre_m"], 0))
        a, b = end["x_m"]
        w = end["width_m"] / 2
        rect(sheet, *p((a, -w)), *p((b, w)), "M-ENV", src, dashed=True)
        if key == "outlet" and room.installation["diffuser"]:
            d = room.installation["diffuser"]["catalogue"]
            sheet.circle((cx, cy), d["outside_mm"] / (2 * sheet.frame.scale), "M-SAD", src)
            sheet.circle((cx, cy), d["opening_mm"] / (2 * sheet.frame.scale), "A-OPEN", src)
        else:
            rect(sheet, *p((a, -w)), *p((b, w)), "M-RAD", src)
        _label(sheet, cx, cy + 3.5, src, src)
        _label(sheet, cx, cy - 6, "SUPPLY" if key == "outlet" else "RETURN", src)
    for key in ("supply", "return_air"):
        item = room.view["items"][key]
        src = item["uid"]
        x0, x1 = item["x_m"]
        radius = room.checks[key]["diameter_mm"] / 2000
        left, low = p((x0, -radius))
        right, high = p((x1, radius))
        rect(sheet, left, low, right, high, "M-NODE", src)
        arrow(sheet, (left + 3, ORIGIN[1]), (right - 3, ORIGIN[1]), "M-LEADER", src, size=2.4)
        _label(sheet, (left + right) / 2, high + 4, src, src)
        sheet.dim((left, low), (right, low), -29, source=src, decimals=0)


def _limits(view, panel):
    """Map the actual projected opening back onto the indoor-to-supply axes."""
    ox, oy = view["origin_m"]
    u, v = view["axis_xy"]
    points = [((x - ox) * u + (y - oy) * v, (y - oy) * u - (x - ox) * v) for x, y in panel["xy_m"]]
    xx, yy = zip(*points, strict=True)
    return min(xx), min(yy), max(xx), max(yy)


def _case(sheet, room):
    p = sheet.frame.paper
    case = room.view["items"]["unit"]
    name = case["uid"]
    x0, x1 = case["x_m"]
    y = case["width_m"] / 2
    rect(sheet, *p((x0, -y)), *p((x1, y)), "M-ENV", name, dashed=True)
    catalogue = room.installation["casing"]["catalogue"]
    a, b = catalogue["depth_mm"] / 2000, catalogue["width_mm"] / 2000
    rect(sheet, *p((-a, -b)), *p((a, b)), "M-NODE", name)
    # These are reservations. Draw no connection to an unconfirmed flange.
    for side in (-1, 1):
        x, y = p((side * (a + x1) / 2, 0))
        _label(sheet, x, y - 1, "T", name)
    _label(sheet, 172, 139, name, name)
    arrow(sheet, (159, 133), (185, 133), "M-LEADER", name, size=3.1)
    sheet.fit_text(172, 125, room.checks["indoor"], 38, 2.2, align="center", source=name)
    _label(sheet, 172, 114, "CASE", name)


def _panels(sheet, room):
    p = sheet.frame.paper
    panels = room.installation["access"]["scenarios"]["left"]
    name = room.view["items"]["unit"]["uid"]
    for key, item in panels.items():
        a, b, c, d = _limits(room.view, item)
        left, low = p((a, b))
        right, high = p((c, d))
        if low < 67 or high > 240:
            raise ValueError("Access outline outside the supported sheet")
        rect(sheet, left, low, right, high, "M-KEY", name, dashed=True)
        sheet.dim((right, low), (right, high), right - 326, source=name, decimals=0, classification="assumed")
        if key == "B":
            sheet.line((left, low), (right, high), "A-PATT", name)
            sheet.line((right, low), (left, high), "A-PATT", name)
            sheet.dim((left, high), (right, high), 16, source=name, decimals=0, classification="assumed")
        y = high - 9
        sheet.circle((105, y), 4, "BSA-RULE", name)
        _label(sheet, 105, y - 1.2, key, name)
        arrow(sheet, (109, y), (left, y), "M-LEADER", name)
        sheet.text(109, y + 2.3, "PANEL " + key, 2.1, source=name)
    dash(sheet, (23, 133), (39, 133), "M-AXIS", name)
    dash(sheet, (305, 133), (319, 133), "M-AXIS", name)


def _note(sheet, room):
    fields = room.installation
    access = fields["access"]
    pressure = fields["pressure_budget"]
    ref = room.zone
    locator.draw(sheet, room, notes=False)
    lines = [
        "PLAN FROM ABOVE. AIR FLOWS RIGHT.",
        "B SHOWN ON LEFT OF AIRFLOW.",
        "CONFIRM ACTUAL SERVICE HAND.",
        "EDGE TO ROOM BOUNDARY IN PLAN",
    ]
    for side in ("left", "right"):
        panels = access["scenarios"][side]
        if all(v["clear_in_model"] for v in panels.values()):
            edge = min(v["minimum_edge_mm"] for v in panels.values())
            lines.append(f"{side.upper()} HAND     {edge:.1f} mm   /   MODEL")
        else:
            lines.append(side.upper() + " HAND     CHECK OBSTRUCTION")
    lines += ["CHECK OPENING AND REMOVAL PATH.", "CONFIRM CEILING AND SUPPORTS."]
    strip(sheet, 224, "ACCESS CHECK", lines, step=4.92, source=ref)
    table = Grid(sheet, 20, 257, (50, 30), 5, step=7.5)
    top = table.draw("EXTERNAL PRESSURE    /    MODEL")
    test = next(t for t in pressure["assumed_extra_loss"] if t["add_pa"] == 5)
    for i, (label, value) in enumerate(
        (
            ("DESIGN FLOW", f"{room.checks['supply']['flow_l_s']:g} L/s"),
            ("MODELLED PATH", f"{pressure['duty_pa']:.2f} Pa"),
            ("STANDARD TARGET", f"{pressure['target_pa']:g} Pa"),
            ("MARGIN", f"{pressure['spare_pa']:+.2f} Pa"),
            ("MARGIN IF LOSS +5 Pa", f"{test['margin_pa']:+.2f} Pa"),
        )
    ):
        table.cell(top, i, 0, label, align="left")
        table.cell(top, i, 1, value, source=ref, bold=i >= 3, calculated=True)
    sheet.line((20, 211), (100, 211), "BSA-RULE")
    sheet.text(21, 204.5, "CHECK TRANSITION AND FILTER LOSSES.", 2.04, source=ref)
    sheet.text(21, 198.8, "VERIFY FAN DUTY AND LOW-SPEED THROW.", 2.04, source=ref)
    sheet.text(239, 250, "REFERENCE   /   COORDINATION ONLY", 2.4, bold=True)
    sheet.text(239, 243, "DASHED PANELS SHOW ONE POSSIBLE HAND.", 2.05)
    sheet.text(239, 237.5, "DO NOT CUT FROM THIS DRAWING.", 2.05, bold=True)


def compose(room):
    if not room.access_no:
        raise ValueError("No bound service openings")
    title = "INDOOR ACCESS   " + room.zone
    scale = 10
    frame = Frame(scale, -ORIGIN[0] * scale, -ORIGIN[1] * scale, (-1.5, -0.6, 1.5, 1.05))
    sheet = start(frame, room.plan, room.access_no, title, room.model_hash, scaled=True)
    sheet.text(13, 278, "MECHANICAL SERVICES    /    CEILING ACCESS PLAN", 3.5, bold=True)
    sheet.fit_text(
        331, 278, room.zone + "    /    " + room.use, 110, 3.2, align="right", bold=True, source=room.zone
    )
    sheet.line((7, 271), (337, 271), "BSA-RULE")
    _terminals(sheet, room)
    _panels(sheet, room)
    _case(sheet, room)
    _note(sheet, room)
    _footer(sheet, room)
    return finish(sheet, title, room.access_no, "1", "ENLARGED PLAN   " + room.detail, scaled=True)


def _footer(sheet, room):
    evidence = room.installation
    guard = evidence["guard"]
    unit = evidence["mounting"]["unit"]
    state = "HOLD" if room.held else "REVIEW"
    if room.disagreement:
        state = "CHECK HOSTS"
    sheet.line((7, 65), (337, 65), "BSA-RULE")
    for x in (117, 227):
        sheet.line((x, 34), (x, 65), "BSA-RULE")
    minimum = guard["minimum_each_mm"]
    condition = f"EACH STRAIGHT RUN   {minimum:g} MIN." if minimum else "CONFIRM GUARD WITH SUPPLIER."
    for x, heading, lines in (
        (
            12,
            "01    /    OPENINGS",
            (
                "A    ACCESS BELOW THE INDOOR UNIT.",
                "B    ACCESS TO THE CONTROL BOARD.",
                "PLASTERBOARD CEILING ASSUMED.",
            ),
        ),
        (
            122,
            "02    /    RESERVATIONS",
            (
                "DASHED BOXES SHOW THE ALLOCATED SPACE.",
                f"T    TRANSITION ALLOWANCE   {evidence['casing']['transition_space_each_mm']:g} EACH END.",
                "CONFIRM FLANGES BEFORE DETAILING.",
            ),
        ),
        (
            232,
            "03    /    FAN GUARD     " + state,
            (
                condition,
                f"BASE IF CENTRED    {evidence['mounting']['centred_base_mm']:g} ABOVE FLOOR.",
                "SEE DB68-08131A-03   /   pp. 7, 10.",
            ),
        ),
    ):
        sheet.fit_text(x, 58, heading, 99, 2.6, bold=True, source=unit)
        for i, line in enumerate(lines):
            sheet.fit_text(x, 51 - i * 5.9, line, 99, 2.18, source=unit)
    sheet.text(213, 22, room.section_no, 2.35, bold=True)
    sheet.text(236, 22, "M-002", 2.35, bold=True)
