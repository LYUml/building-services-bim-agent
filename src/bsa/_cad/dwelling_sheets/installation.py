"""Measured air path and limited mounting screens. Show unknowns explicitly."""

from .common import strip

NUMBER = "M-002"
TITLE = "AIR PATH AND INSTALLATION"


def notes(sheet, summary, brief):
    status = summary["installation"]
    count = len(status["held_zones"])
    limit = brief["limits"]["free_m"] * 1000
    strip(
        sheet,
        290,
        "HOLD POINTS",
        (
            f"HELD ZONES     {count}  OF  {summary['rooms']}",
            f"BELOW MINIMUM     {len(status['height_failures'])}",
            "CHECK EVERY HOLD IN THE RECORD.",
            "A DASH MEANS NO BOUND VALUE.",
            "CONFIRM HAND, SERVICE CLEARANCE,",
            "SOFFIT, SUPPORTS AND DRAINAGE.",
        ),
        step=4.8,
    )
    strip(
        sheet,
        250,
        "HEIGHT BASIS",
        (
            "DB68-08131A-03   /   pp. 7, 10",
            "CENTRED UNDERSIDE   2200 MIN.",
            "UP TO 2500, CHECK BOTH RUNS",
            "AT 300 MIN. EACH. SEE M-A SERIES.",
            "ALLOW 20 ABOVE AND BELOW CASE.",
            "CHECK HATCHES A AND B ON SITE.",
        )
        if "guard" in summary
        else (
            "FDXM    /    4P550955-1D, p. 21",
            "CHECK UNDERSIDE ABOVE FLOOR.",
            "BOUND IS LOWER OF AIR AXIS AND",
            "ROOM HEIGHT LESS BODY HEIGHT.",
            "CENTRED SETS AXIS AT MID-HEIGHT.",
            "NO ADDITIONAL VOID ASSUMED.",
        ),
        step=4.8,
    )
    strip(
        sheet,
        210,
        "OUTLET BASIS",
        (
            "TITUS TMRA SUBMITTAL    /    p. 1",
            "CEILING AT BOX UNDERSIDE ASSUMED.",
            "CHECK THE SIDE ENTRY AND NECK.",
            f"FREE HEIGHT TARGET    {limit:g} mm",
            "CONFIRM THE CEILING GRID, THROW,",
            "FAN SETTING AND FILTER LOSSES.",
        ),
        step=4.8,
    )


def air(r):
    c = r.checks
    p = c["pressure"]
    s = c["supply"]
    fan = r.installation["fan"]
    return (
        r.zone,
        f"{s['flow_l_s']:g}",
        f"{s['diameter_mm']:g}",
        f"{1000 * p['duct_m']:.0f}",
        f"{p['velocity_ms']:.2f}",
        f"{100 * c['coverage']:.1f}",
        f"{c['throw_ratio']:.2f}",
        f"{p['external_pa']:.2f}",
        f"{p['spare_pa']:+.2f}",
        f"{fan['available_pa']:.2f}" if fan else "-",
        "REVIEW" if c["failures"] else "PASS",
    )


def heights(r):
    i = r.installation
    m = i["mounting"]
    case = i["casing"]
    key = (r.zone, r.section_no, m["unit"], f"{m['axis_mm']:g}", f"{m['room_height_mm']:g}")
    if case:
        d = case["catalogue"]
        data = (
            f"{d['width_mm']} x {d['depth_mm']} x {d['height_mm']}",
            f"{m['centred_base_mm']:g}",
            r.access_no or f"{m['upper_bound_mm']:g}",
            f"{d['minimum_base_mm']}",
            f"{case['centred_base_margin_mm']:+g}" if r.access_no else f"{m['margin_mm']:+g}",
        )
    else:
        data = ("-",) * 5
    return (*key, *data, "CHECK" if r.disagreement else "HOLD" if r.held else "REVIEW")


def outlets(r):
    i = r.installation
    plate = i["diffuser"]
    case = i["casing"]
    supply = r.view["items"]["outlet"]
    key = (r.zone, supply["uid"], supply["reference"] or "-")
    if plate:
        d = plate["catalogue"]
        values = (
            f"{plate['ceiling_mm']:g}",
            f"{d['opening_mm']:g}",
            f"{d['outside_mm']:g}",
            f"{plate['face_overhang_each_mm']:+.2f}",
            f"{d['open_mm']:g}",
            f"{plate['open_clear_mm']:.2f}",
            f"{plate['open_free_margin_mm']:+.2f}",
        )
    else:
        values = ("-",) * 7
    return (*key, *values, f"{case['transition_space_each_mm']:g}" if case else "-")


def tables(summary):
    return (
        (
            "01     /     DUCT AND FAN DUTY     /     SUPPLY AND RETURN",
            air,
            (19, 27, 27, 30, 28, 31, 31, 34, 34, 32, 37),
            (
                "ZONE",
                "Q L/s",
                "DIA. mm",
                "L SUM mm",
                "V m/s",
                "COVER %",
                "T50 RATIO",
                "LOSS Pa",
                "SPARE Pa",
                "H TAP Pa",
                "CIRCUIT",
            ),
            "L sums the two straight runs. Spare is relative to 25 Pa. The published pressure band does not establish H tap duty. Verify filter and transition losses and low speed throw."
            if "guard" in summary
            else "L sums clear duct lengths. Spare uses the brief pressure limit. H tap is a separate curve reading. Allow for actual transitions and filters before selecting the fan.",
        ),
        (
            "02     /     INDOOR INSTALLATION     /     HEIGHTS ABOVE ROOM FLOOR IN mm",
            heights,
            (19, 25, 22, 24, 24, 56, 30, 30, 30, 35, 35),
            (
                "ZONE",
                "SECTION",
                "UNIT",
                "AXIS",
                "ROOM",
                "CASE W x D x H",
                "CENTRED",
                "ACCESS" if "guard" in summary else "BOUND",
                "MINIMUM",
                "MARGIN",
                "DECISION",
            ),
            "Centred is the assumed case underside. Margin equals centred less minimum. See the access sheet for the two straight duct lengths. Verify actual heights before installation."
            if "guard" in summary
            else "Centred and bound refer to the indoor unit base. Margin equals bound less minimum. Hold includes any installation failure on any host. Check indicates differing host results.",
        ),
        (
            "03     /     DIFFUSER AND CONNECTION SPACE     /     mm",
            outlets,
            (19, 25, 30, 29, 26, 27, 35, 27, 38, 35, 39),
            (
                "ZONE",
                "OUTLET",
                "TYPE",
                "CEILING",
                "CUT DIA.",
                "FACE DIA.",
                "OVERHANG",
                "DROP",
                "FREE OPEN",
                "MARGIN",
                "UNIT END",
            ),
            "Overhang is the face projection past each side of its box. Margin refers to free height with the face open. Unit end is the allowance per transition for a centred casing.",
        ),
    )
