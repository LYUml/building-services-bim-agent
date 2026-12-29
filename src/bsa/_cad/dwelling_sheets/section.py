"""One dimensioned longitudinal A3 per served zone."""

from ..sheet_templates.grid import Grid
from . import cut, locator
from .common import finish, start


def _block(sheet, x, widths, heading, pairs, source):
    table = Grid(sheet, x, 86, widths, len(pairs), step=8.7)
    top = table.draw(heading)
    for i, (name, value) in enumerate(pairs):
        table.cell(top, i, 0, name, align="left", h=2.13)
        table.cell(top, i, 1, value, align="left", h=2.19, source=source, calculated=True, bold=i == 4)


def _data(sheet, room):
    for x in (117, 227):
        sheet.line((x, 34), (x, 86), "BSA-RULE")
    c = room.checks
    ret, sup = c["return_air"], c["supply"]
    source = c["supply"]["source"]

    def branch(b):
        return f"D{b['diameter_mm']:g}   x   {1000 * b['length_m']:.0f} LONG"

    _block(
        sheet,
        7,
        (51, 59),
        "01    /    MEASURED AIR PATH",
        (
            (ret["mark"] + "    RETURN", branch(ret)),
            (sup["mark"] + "    SUPPLY", branch(sup)),
            ("DUTY AT TERMINAL", f"{sup['flow_l_s']:g} L/s"),
            ("PATH LOSS", f"{c['pressure']['external_pa']:.2f} Pa"),
            ("BRIEF MARGIN", f"{c['pressure']['spare_pa']:+.2f} Pa"),
        ),
        room.zone,
    )
    mount = room.installation["mounting"]
    unit = room.installation["casing"]
    lines = [
        ("AIR AXIS", f"{mount['axis_mm']:g} ABOVE FLOOR"),
        ("BOX UNDERSIDE", f"{mount['envelope_mm']:g} ABOVE FLOOR"),
    ]
    if unit:
        body = unit["catalogue"]
        lines.extend(
            (
                ("BASE IF CENTRED", f"{mount['centred_base_mm']:g} ABOVE FLOOR"),
                ("REQUIRED BASE", f"{body['minimum_base_mm']} MIN."),
                ("BASE MARGIN", f"{unit['centred_base_margin_mm']:+g}   /   IF CENTRED")
                if room.access_no
                else ("BEST BASE MARGIN", f"{mount['margin_mm']:+g}   /   UPPER BOUND"),
            )
        )
    else:
        lines.extend((("ASSUMED BASE", "-"), ("REQUIRED BASE", "-"), ("DATA", "CHECK MANUFACTURER")))
    _block(sheet, 117, (52, 58), "02    /    INDOOR UNIT     " + c["indoor"], lines, source)
    plate = room.installation["diffuser"]
    if plate:
        d = plate["catalogue"]
        fields = [
            ("ASSUMED CEILING", f"{plate['ceiling_mm']:g} ABOVE FLOOR"),
            ("CUT / FACE DIA.", f"{d['opening_mm']:g}   /   {d['outside_mm']:g}"),
            ("OPEN DROP", f"{d['open_mm']:g} BELOW CEILING"),
            ("FREE WHEN OPEN", f"{plate['open_clear_mm']:.2f}"),
            ("FREE MARGIN", f"{plate['open_free_margin_mm']:+.2f}   /   ASSUMED"),
        ]
    else:
        fields = [(name, "-") for name in ("CEILING", "CUT / FACE DIA.", "OPEN DROP", "FREE WHEN OPEN")]
        fields.append(("DATA", "CHECK TERMINAL"))
    part = room.view["items"]["outlet"]
    _block(
        sheet, 227, (52, 58), "03    /    SUPPLY FACE     " + (part["reference"] or ""), fields, part["uid"]
    )


def _mounting(sheet, room, base):
    v = room.view
    case = room.installation["casing"]
    p = sheet.frame.paper
    status = "HOLD" if room.held else "REVIEW"
    note = "CHECK FIELD DIMENSIONS AND SERVICE ACCESS"
    if case:
        body = case["catalogue"]
        mount = room.installation["mounting"]
        left, y = p((-body["depth_mm"] / 2000, v["axis_z_m"] - body["height_mm"] / 2000))
        if sheet.frame.scale <= 25:
            sheet.dim(
                (left, base),
                (left, y),
                2.8,
                decimals=1 if room.access_no else 0,
                source=mount["unit"],
                classification="assumed",
            )
        margin = mount["margin_mm"]
        if margin < 0:
            note = f"UNIT BASE AT LEAST {-margin:g} BELOW MINIMUM"
        else:
            note = "CONFIRM ACTUAL BASE AND SOFFIT"
    if room.access_no:
        note = "SEE " + room.access_no + " FOR DUCT LENGTHS AND ACCESS. VERIFY BASE AND GUARD ON SITE."
    if room.disagreement:
        note = "HOST CHECKS DIFFER. SEE INSTALLATION RECORD."
    # Keep the drawing note outside extension lines and leaders.
    sheet.fit_text(
        172,
        89.5,
        status + "    /    " + note,
        228,
        2.5,
        minimum=1.85,
        align="center",
        bold=True,
        source=room.zone,
        calculated=True,
    )


def compose(room):
    title = "SECTION   " + room.zone
    # The access series can use the two extra millimetres at each side
    # while keeping 28.5 mm clear of the frame for the level dimensions.
    frame = cut.frame(room.view, width_mm=273 if room.access_no else 269)
    sheet = start(frame, room.plan, room.section_no, title, room.model_hash, scaled=True)
    sheet.text(13, 278, "AIR DISTRIBUTION    /    LONGITUDINAL SECTION", 3.5, bold=True)
    sheet.fit_text(
        331, 278, room.zone + "    /    " + room.use, 110, 3.2, align="right", bold=True, source=room.zone
    )
    sheet.line((7, 271), (337, 271), "BSA-RULE")
    base, _ = cut.room_cut(sheet, room)
    cut.circuit(sheet, room)
    _mounting(sheet, room, base)
    locator.draw(sheet, room)
    _data(sheet, room)
    sheet.text(213, 22, "M-001", 2.35, bold=True)
    sheet.text(230 if room.access_no else 236, 22, "M-002", 2.35, bold=True)
    if room.access_no:
        sheet.text(247, 22, room.access_no, 2.35, bold=True)
    return finish(sheet, title, room.section_no, "1", "ENLARGED PLAN   " + room.detail, scaled=True)
