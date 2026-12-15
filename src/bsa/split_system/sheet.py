"""Longitudinal sections and a readback schedule on a native A1 sheet."""

from .performance import DATA
from .low_speed import sheet_value
from . import labels, sheet_sets, transit, window_heads


def drawing(m, lv, idx, service, receipt, b):
    nodes = receipt["services"]["items"]
    rows = lv["rooms"]
    if not 1 <= len(rows) <= sheet_sets.CAPACITY:
        raise ValueError("Use up to six systems per service sheet")
    run = max(nodes["L" + r["key"][1:]]["m"] for r in rows)
    height = min(178.0, 406 / len(rows))
    scale = next(
        q
        for q in (10, 15, 20, 25, 30, 40, 50, 60, 75, 100, 125, 150, 200)
        if (run + 1.74) * 1000 / q < 192 and 1300 / q + 34 < height
    )
    number = f"M-{idx + 501:03d}"
    below = {}
    source = m["source"]
    layers = {
        "H-TEXT": (7, 20),
        "H-FRAME": (8, 18),
        "H-UNIT": (7, 40),
        "P-PAIR": (5, 40),
        "P-DRAIN": (3, 40),
        "H-DIM": (7, 18),
        "A-WALL": (8, 25),
    }
    doc = dict(
        schema="bsa.drawing-document/1",
        source=source,
        units="mm",
        layers={
            k: dict(color=c, lineweight=weight) for k, (c, weight) in layers.items()
        },
        blocks={},
        entities=[],
        sheet=dict(
            paper="A1",
            scale=scale,
            title="MECHANICAL    /    SPLIT SERVICES",
            number=number,
            typeface="sans",
            window=[0, 0, 836 * scale, 588 * scale],
            reference_length=50 * scale,
        ),
    )

    def point(x, y):
        return [round(x * scale, 5), round(y * scale, 5)]

    def put(kind, layer, **kw):
        doc["entities"].append(
            dict(
                id="K" + str(1 + len(doc["entities"])),
                kind=kind,
                layer=layer,
                source=source,
                classification="design_target",
                **kw,
            )
        )

    def line(x, y, u, v, ink="H-FRAME"):
        put("line", ink, start=point(x, y), end=point(u, v))

    def rect(x, y, w, h, ink="H-UNIT"):
        put(
            "polyline",
            ink,
            closed=True,
            points=[point(x, y), point(x + w, y), point(x + w, y + h), point(x, y + h)],
        )

    def txt(x, y, value, h=3.45, strong=False):
        put(
            "text",
            "H-TEXT",
            insert=point(x, y),
            text=str(value),
            height=h * scale,
            rotation=0,
            **({"emphasis": "bold"} if strong else {}),
        )

    def table(y, cols, values, bold=False):
        for x, label in zip(cols, values, strict=True):
            txt(x, y, label, 3.18, bold)

    for y in (571, 534, 84, 48):
        line(5, y, 831, y)
    line(458, 84, 458, 571)
    line(622, 48, 622, 6)
    txt(
        319,
        576,
        "BUILDING  "
        + str(m["building"])
        + "    /    FLOOR  "
        + str(m.get("ifc_floors", {}).get(lv["id"], lv["id"])),
        3.6,
        True,
    )
    txt(674, 576, "MECHANICAL    /    DESIGN REVIEW", 3.5, True)
    txt(
        15,
        550,
        "01    Section and plan    /    Split services" + sheet_sets.title(lv),
        7.7,
        True,
    )
    txt(
        15,
        539,
        f"Scale  1 : {scale}   /   Along each route    /    Dimensions in mm    /    Plan reads liquid, gas and drain from top    /    Local datum {lv['z']:+.3f} m",
    )
    txt(471, 550, "02    Outdoor units and line sets", 7, True)
    txt(
        471,
        539,
        "Coordinates and elevations in m    /    Actual straight pipe lengths    /    Copper outside diameters in mm",
        3.3,
    )
    head = [472, 499, 539, 570, 601, 633, 663, 690, 719, 756, 798]
    table(
        521,
        head,
        [
            "ID",
            "MODEL",
            "EAST",
            "NORTH",
            "LEVEL",
            "kg",
            "L OD",
            "G OD",
            "L / G m",
            "R32 kg",
            "LwA",
        ],
        True,
    )
    txt(471, 399, "03    Condensate and air balance", 6.35, True)
    txt(
        471,
        388,
        "Gravity to proposed air break. H and L filter flows use the same balancing setting. Verify delivery and drainage on site.",
        3.4,
    )
    airhead = [472, 499, 532, 568, 603, 634, 665, 706, 748, 790]
    table(
        372,
        airhead,
        [
            "ID",
            "RUN m",
            "FALL mm",
            "GRADE",
            "L/h",
            "H L/s",
            "TRIM Pa",
            "H filt L/s",
            "L filt L/s",
            "NC max",
        ],
        True,
    )
    for i, r in enumerate(rows):
        key = r["key"]
        j = key[1:]
        u = nodes["U" + j]
        outdoor = nodes["O" + j]
        gas = nodes["G" + j]
        liquid = nodes["L" + j]
        cond = nodes["C" + j]
        result = service["rooms"][key]
        air = result["air"]
        c = result["condensate"]
        spec = DATA["devices"][u["comment"].split()[0]]
        y = 521 - 16 * (i + 1)
        line(472, y + 7, 819, y + 7)
        table(
            y,
            head,
            [
                "O" + j,
                result["outdoor"],
                *[f"{v:+.3f}" for v in outdoor["xyz"]],
                result["mass_kg"],
                f"{liquid['od_mm']:g}",
                f"{gas['od_mm']:g}",
                f"{liquid['m']:.3f}",
                f"{result['refrigerant']['charge_kg']:.2f}",
                result["cooling_lwa"],
            ],
        )
        y = 372 - 16 * (i + 1)
        line(472, y + 7, 819, y + 7)
        table(
            y,
            airhead,
            [
                key,
                f"{c['plan_m']:.3f}",
                f"{c['fall_mm']:.1f}",
                f"{100 * c['slope']:.1f}%",
                f"{c['peak_lph']:.2f}",
                f"{air['target_lps']:g}",
                f"{air['trim_pa']:.1f}",
                f"{air['dirty_lps']:.1f}",
                sheet_value(air),
                air["terminal_nc_upper"],
            ],
        )
        top = 523 - height * i
        txt(
            16,
            top - 3,
            key + "   /   " + u["comment"] + "    +    T" + j + "  air break",
            4,
            True,
        )
        y = top - 0.48 * height
        k = 1000 / scale
        x = 18 + (0.90 if spec["size_mm"][0] < 800 else 1.30) * k
        # Same scale and orientation as the section. Separate plan paths retain port offset.
        sleeve_note = ""
        if "sleeve" in result:
            length = result["sleeve"]["longest_m"]
            sleeve_note = f" / Wall path max {1000 * length:.0f} mm"
        txt(
            240,
            top - 3,
            f"PLAN / U{j} to O{j} / Setback {result.get('setback_m', b['split']['back_from_inner_face_m']):.3f} m"
            + sleeve_note,
            3.5,
            True,
        )
        txt(182, top - 3, "SECTION", 3.5, True)
        txt(400, top - 3, "S" + j + " " + air.get("terminal", "TMRA"), 3.5, True)
        if "wind" in service:
            from .wind import label

            txt(240, top - height + 7, label("O" + j, service["wind"]), 3.18, True)
        if gap_note := window_heads.note(key, result):
            txt(16, top - height + 13.5, gap_note, 3.18, True)
        if wall_note := transit.note(key, result):
            txt(240, top - height + 13.5, wall_note, 3.18, True)
        line(228, top + 1, 228, top - height + 15)
        w = 0.9 if spec["size_mm"][0] < 800 else 1.30
        start = 240 + w * k
        end = start + liquid["m"] * k
        end_c = start + c["plan_m"] * k
        mid_plan = top - height * 0.48
        rect(240, mid_plan - 0.45 * k, w * k, 0.90 * k)
        rect(
            end,
            mid_plan - spec["size_mm"][0] / (2 * scale),
            spec["size_mm"][1] / scale,
            spec["size_mm"][0] / scale,
        )
        rect(end_c, mid_plan - 0.2025 * k, 0.13 * k, 0.105 * k)
        for offset, stop, ink in (
            (0.15, end, "P-PAIR"),
            (0.015, end, "P-PAIR"),
            (-0.15, end_c, "P-DRAIN"),
        ):
            yy = mid_plan + offset * k
            line(start, yy, stop, yy, ink)
        plane = end - result.get("setback_m", b["split"]["back_from_inner_face_m"]) * k
        for t in (-1, 1):
            line(
                plane, mid_plan + t * 0.22 * k, plane, mid_plan + t * 0.47 * k, "A-WALL"
            )
        put(
            "dimension",
            "H-DIM",
            p1=point(start, mid_plan - 0.5 * k),
            p2=point(end_c, mid_plan - 0.5 * k),
            distance=-4 * scale,
            text_height=3.3 * scale,
        )
        x2 = x + liquid["m"] * k
        x3 = x + c["plan_m"] * k
        iw = 0.45 if spec["size_mm"][0] < 800 else 0.65
        mid = u["xyz"][2]

        def z(t):
            return y + (t - mid) * k

        rect(x - 2 * iw * k, z(mid - 0.22), 2 * iw * k, 0.44 * k)
        rect(
            x2,
            z(outdoor["xyz"][2] - spec["size_mm"][2] * 0.0005),
            spec["size_mm"][1] / scale,
            spec["size_mm"][2] / scale,
        )
        rect(x3, z(cond["end"][2] - 0.08), 0.13 * k, 0.16 * k)
        wall = x2 - result.get("setback_m", b["split"]["back_from_inner_face_m"]) * k
        line(wall, z(mid + 0.114), wall, z(mid + 0.228), "A-WALL")
        line(wall, z(mid - 0.30), wall, z(cond["end"][2] - 0.06), "A-WALL")
        if part := result.get("partition"):
            low, high = part["band_m"]
            for d in (part["near_m"], part["far_m"]):
                post = wall - d * k
                line(post, z(high), post, z(high + 0.12), "A-WALL")
                line(post, z(low - 0.12), post, z(low), "A-WALL")
                for t in (-1, 1):
                    px = plane - d * k
                    line(
                        px,
                        mid_plan + t * 0.215 * k,
                        px,
                        mid_plan + t * 0.47 * k,
                        "A-WALL",
                    )
        line(x, z(gas["start"][2]), x2, z(gas["end"][2]), "P-PAIR")
        line(x, z(cond["start"][2]), x3, z(cond["end"][2]), "P-DRAIN")
        above = z(mid + 0.23)
        put(
            "dimension",
            "H-DIM",
            p1=point(x, above),
            p2=point(x2, above),
            distance=5 * scale,
            text_height=3.3 * scale,
        )
        txt(x - 2 * iw * k + 2, y - 1.55, "U" + j, 2.9, True)
        below[doc["entities"][-1]["id"]] = point(x - 2 * iw * k, z(mid - 0.22) - 5)
        txt(
            x2 + spec["size_mm"][1] / scale + 2.5,
            z(outdoor["xyz"][2]) - 1.5,
            "O" + j,
            2.85,
            True,
        )
        txt(
            16,
            top - height + 7,
            f"C{j}    DN20    /    Invert fall {c['fall_mm']:.1f} mm    /    Centre  {cond['start'][2]:+.3f} to {cond['end'][2]:+.3f} m    /    {c['spans']} support spans",
            3.18,
        )
        line(15, top - height + 3, 446, top - height + 3)
    from .terminals import panel_notes, panel_note_y

    names = [service["rooms"][r["key"]]["air"].get("terminal") for r in rows]
    for i, note in enumerate(panel_notes(names)):
        txt(472, panel_note_y(i), note, 3.35, i == 0)
    direct = service.get("balanced_ventilation")
    noise = (
        direct["noise"]
        if direct
        else service["noise"].get(lv["id"]) or service["noise"]["combined"]
    )
    governing = noise.get("hood_allowance", {}).get("noise", noise)
    line(458, 254, 831, 254)
    txt(471, 235, "04    Critical receiver and provisions", 6.35, True)
    for i, msg in enumerate(
        [
            (
                "Sound with hood travel at "
                if "hood_allowance" in noise
                else "Combined sound bound at "
                if direct
                else "Cooling upper bound at "
                if noise.get("whole_window")
                else "Cooling noise at "
            )
            + f"{governing['critical']}    {governing['worst_dba']:.1f} dBA      /      Project target {b['split']['window_dba']:g} dBA",
            (
                "All surveyed floors. Condensers, ventilation fans and hoods. See M-301 for the air routes."
                if direct
                else f"{noise['source_count']} units across {len(noise['source_levels'])} source floors."
                if "source_levels" in noise
                else "All surveyed floors."
                if b["split"].get("all_storeys")
                else "This floor only."
            )
            + (
                ""
                if direct
                else " All units operating. Confirm ambient level, reflections, vibration and vibration isolation."
            ),
            "Outdoor access and discharge are reserved. Verify bracket, structure and safe maintenance access.",
            "The service opening is proposed. Survey the wall and confirm fire and weather sealing.",
            "Verify pipe insulation, R32 application limits, pump batch flow and receptor capacity before installation.",
            "Fan H setting. Check final balancing, noise, measured airflow and local air speed after commissioning.",
            f"Nominal window centre peak {noise['centre_peak_dba']:.1f} dBA. Recheck hood positions and fan balance on site."
            if "hood_allowance" in noise
            else f"Peak at window centres {noise['centre_peak_dba']:.1f} dBA. Upper bound uses nearest point per unit. Verify on site."
            if noise.get("whole_window")
            else "See the performance report for pressure, resistance, receiver assumptions and annual comparison.",
        ]
    ):
        txt(472, 213 - i * 17, msg, 3.66, i == 0)
    for x, label, ink in [
        (16, "Liquid and gas pair", "P-PAIR"),
        (228, "Gravity drain", "P-DRAIN"),
        (435, "Unit reservation", "H-UNIT"),
        (637, "Inner wall plane", "A-WALL"),
    ]:
        line(x, 66, x + 24, 66, ink)
        txt(x + 28, 64, label, 3.65)
    from bsa.roomair.sheet import source_note

    source_label, note = source_note(m, services=True)
    txt(15, 33, source_label, 3.4, True)
    txt(108, 20, note, 3.18)
    txt(
        108,
        10,
        "Air breaks are proposed connection points. No connection to an existing sanitary or storm system is assumed.",
        3.18,
    )
    txt(640, 30, "HVAC     /     " + number, 5.7, True)
    txt(640, 16, "SPLIT SERVICES    /    DESIGN REVIEW", 3.6, True)
    return labels.section_tags(doc, below)
