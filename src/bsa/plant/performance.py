"""Report the reopened model at explicit design points with source and review limits."""

from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor


def change_text(change):
    return "%s   %.0f to %.0f mm" % (
        change["duct"],
        change["before_mm"],
        change["after_mm"],
    )


def publish(path, m, b, zones, r, hashes):
    c = Canvas(str(path), pagesize=(842, 595))
    c.setTitle("Air system performance | " + m["building"])
    c.setAuthor("Building Services BIM Agent")
    navy = "#153749"
    grey = "#415864"
    sea = "#006C67"
    rust = "#9C3D1D"

    def text(x, y, v, h=10, col=grey, bold=False):
        c.setFillColor(HexColor(col))
        c.setFont("Helvetica-Bold" if bold else "Helvetica", h)
        c.drawString(x, 595 - y, str(v))

    def row(y, xs, vals, head=False):
        if head:
            c.setFillColor(HexColor("#E5EFEF"))
            c.rect(34, 595 - y - 6, 774, 20, fill=1, stroke=0)
        for x, v in zip(xs, vals, strict=True):
            text(x, y, v, 9 if head else 10, navy if head else grey, head)

    def page(title, small):
        text(
            36,
            35,
            "AIR SYSTEM PERFORMANCE     /     "
            + m["building"]
            + "     /     "
            + m["use"].upper(),
            10,
            sea,
            True,
        )
        text(673, 35, "FOR DESIGN REVIEW", 10, rust, True)
        text(36, 74, title, 24, navy, True)
        text(36, 96, small, 10)
        text(36, 564, m["source"] + "    /    " + m["attribution"], 8)
        text(778, 564, "%02d" % c.getPageNumber(), 10, sea, True)

    d = r["plant"]
    page(
        "Rooftop plant and distribution",
        "Reopened duct duties and dimensions    /    Coincident summer and winter design points    /    All outdoor air",
    )
    for x, tag, val in [
        (36, "OUTDOOR AIR", "%.0f m3/h" % d["q"]),
        (232, "COOLING COIL", "%.2f kW thermal" % d["cooling_coil_kw"]),
        (428, "WINTER BYPASS", "%.2f kW thermal" % d["frost_bypass_heat_kw"]),
        (624, "BOTH FANS", "%.2f kW electric" % sum(d["fan_electric_kw"])),
    ]:
        text(x, 139, tag, 10, sea, True)
        text(x, 165, val, 17, navy, True)
    xs = [40, 199, 344, 483, 628]
    row(
        202,
        xs,
        ["AIR PATH", "INDEX TERMINAL", "STATIC  Pa", "FAN INPUT  kW", "DUCT RUN  m"],
        True,
    )
    for i, k in enumerate(r["critical"]):
        row(
            227 + i * 23,
            xs,
            [
                ["Outdoor to supply", "Extract to relief"][i],
                k,
                "%.2f Pa" % d["static_pa"][i],
                "%.3f" % d["fan_electric_kw"][i],
                "%.2f" % sum(r["ducts"][key]["m"] for key in r["paths"][k]),
            ],
        )
    text(36, 287, "Heat recovery and conditioning", 15, navy, True)
    for i, line in enumerate(
        [
            "Balanced counterflow    /    UA %.0f W/K    /    effectiveness %.1f%%    /    summer recovery %.1f kW    /    winter recovery %.1f kW"
            % (b["ua_w_k"], 100 * d["recovery"], *d["recovered_kw"]),
            "Summer    /    air after recovery %.2f C    /    ideal saturated coil outlet %.2f C    /    condensate %.1f kg/h    /    trim heat %.1f kW"
            % (
                d["summer_entering_c"],
                d["coil_exit_c"],
                d["condensate_kg_h"],
                d["reheat_kw"],
            ),
            "Winter    /    entering coil %.2f C    /    heating with recovery %.1f kW    /    relief %.2f C    /    check frost control"
            % (d["winter_entering_c"], d["heating_coil_kw"], d["winter_discharge_c"]),
            "Supply fan input becomes air heat. The winter bypass duty assumes no heat recovery. Verify coil selection at both conditions.",
            "Duct barrels %.2f m    /    lateral surface %.2f m2    /    %d traced terminals    /    %d editable objects checked"
            % (r["length_m"], r["surface_m2"], r["traced"], r["checked"]),
        ]
    ):
        text(36, 311 + i * 22, line, 10.45)
    text(36, 444, "Limits of use", 14, rust, True)
    for j, s in enumerate(
        [
            "Packaged heat-pump duty targets. Check certified capacity, pressure curves, controls, reheat source, drain falls and maintenance access.",
            "Room sensible loads use steady conditions. Confirm diversity, minimum ventilation, part-load control, mixing, throw and noise.",
            "Product COP and operating schedules are unverified. Compressor electricity, annual energy and compliance remain open.",
        ]
    ):
        text(36, 470 + j * 20, s, 10)
    c.showPage()
    history = r.get("pressure_revision", {})
    changes = history.get("steps", [])
    for start in range(0, len(changes), 12):
        page(
            "Pressure and duct selection",
            "Fixed geometry and design flows    /    Least additional straight duct surface within the tested sizes    /    Verify installed fan curves",
        )
        cols = [40, 207, 374, 541, 680]
        row(
            132,
            cols,
            ["AIR PATH", "INITIAL   Pa", "LIMIT   Pa", "REOPENED   Pa", "RESERVE   Pa"],
            True,
        )
        for index, code in enumerate("SE"):
            end = d["static_pa"][index]
            cap = r["limits_pa"][code]
            row(
                156 + index * 20,
                cols,
                [
                    ["Supply", "Extract"][index],
                    "%.2f" % history["original_pa"][code],
                    "%.2f" % cap,
                    "%.2f" % end,
                    "%.2f" % (cap - end),
                ],
            )
        text(
            36,
            207,
            "Added barrel surface %.3f m2. Joint bodies, insulation and fittings excluded. Local resistance follows project assumptions."
            % history["added_m2"],
        )
        cols = [40, 230, 359, 487, 642]
        row(
            237,
            cols,
            [
                "REVISED SEGMENT",
                "FLOW   m3/h",
                "LENGTH   m",
                "LOSS REDUCTION   Pa",
                "PATHS AFFECTED",
            ],
            True,
        )
        for j, change in enumerate(changes[start : start + 12]):
            duct = r["ducts"][change["duct"]]
            row(
                262 + 20 * j,
                cols,
                [
                    change_text(change),
                    "%.0f" % duct["q"],
                    "%.3f" % duct["m"],
                    "%.3f" % change["relief_pa"],
                    len(change["affected"]),
                ],
            )
        text(
            36,
            517,
            "Pressure limit from "
            + (
                "the project budget and supplied fan curves."
                if "fan_curves" in b
                else "the project budget. No fan curve verified."
            ),
            10,
            rust,
        )
        text(
            36,
            535,
            "Allow for uncertainty, fouling, access and unmodelled losses before selecting equipment. Airflow requires commissioning.",
            10,
        )
        c.showPage()
    for i in range(m["storeys"]):
        page(
            "Zone and terminal schedule    /    Level %02d" % (i + 1),
            "Separate sensible, latent and heating peaks    /    Equal supply and extract duty per zone    /    Proposed open floor",
        )
        cols = [40, 130, 225, 329, 436, 545, 661]
        row(
            133,
            cols,
            [
                "ZONE",
                "AREA  m2",
                "COOL  W",
                "LATENT  W",
                "HEAT  W",
                "MIN OA  m3/h",
                "FLOW  m3/h",
            ],
            True,
        )
        for j, z in enumerate(t for t in zones if t["id"].startswith(str(i + 1))):
            k = z["id"]
            row(
                160 + 24 * j,
                cols,
                [
                    k,
                    "%.2f" % z["area_m2"],
                    "%.1f" % z["cool_w"],
                    "%.1f" % z["wet_w"],
                    "%.1f" % z["heat_w"],
                    "%.1f" % z["min_oa_m3h"],
                    "%.0f" % r["ducts"]["BS" + k]["q"],
                ],
            )
        cols = [40, 130, 225, 329, 436, 545, 635, 745]
        row(
            275,
            cols,
            [
                "TERMINAL",
                "BORE  mm",
                "FLOW  m3/h",
                "SPEED  m/s",
                "FRICTION Pa/m",
                "PATH  Pa",
                "BALANCE  Pa",
                "ZETA",
            ],
            True,
        )
        for j, k in enumerate(sorted(t for t in r["paths"] if t[1] == str(i + 1))):
            v = r["ducts"]["B" + k]
            row(
                301 + 23 * j,
                cols,
                [
                    k,
                    "%.0f" % v["mm"],
                    "%.0f" % v["q"],
                    "%.2f" % v["velocity_ms"],
                    "%.2f" % v["gradient"],
                    "%.2f" % r["path_pa"][k],
                    "%.2f" % r["balance_pa"][k],
                    "%.3f" % r["balance_zeta"][k],
                ],
            )
        text(
            36,
            504,
            "Balance is the drop to add. Zeta is based on branch velocity pressure. Select and commission actual balancing devices.",
            10,
            rust,
        )
        text(
            36,
            524,
            "Path pressure includes the weather leg, unit, riser, distribution, terminal and assumed local losses. See the segment register.",
            10,
        )
        c.showPage()
    segments = sorted(r["ducts"].items())
    for offset in range(0, len(segments), 18):
        page(
            "Segment register",
            "Lengths between physical connector faces    /    Duct quantities exclude the joint bodies and equipment",
        )
        cols = [40, 115, 210, 312, 402, 510, 600, 701]
        row(
            132,
            cols,
            [
                "ID",
                "FROM",
                "TO",
                "BORE  mm",
                "FLOW  m3/h",
                "LENGTH  m",
                "SPEED  m/s",
                "LOSS  Pa",
            ],
            True,
        )
        for j, (k, v) in enumerate(segments[offset : offset + 18]):
            row(
                158 + j * 21,
                cols,
                [
                    k,
                    v["a"],
                    v["b"],
                    "%.0f" % v["mm"],
                    "%.0f" % v["q"],
                    "%.3f" % v["m"],
                    "%.2f" % v["velocity_ms"],
                    "%.2f" % v["pa"],
                ],
            )
        c.showPage()
    page(
        "Inputs and evidence",
        "Source model and project assumptions remain distinct. Check the record against site conditions before adopting this design.",
    )
    lines = [
        "Source    /    %d storeys to %.3f m. Identical occupied floor plates at %.3f m intervals are assumed. The plant room is proposed."
        % (m["storeys"], m["height_m"], m["height_m"] / m["storeys"]),
        "Brief    /    %.1f C summer and %.1f C winter outdoors. Room setpoints %.1f and %.1f C. Supply %.1f and %.1f C."
        % (
            b["summer_c"],
            b["winter_c"],
            b["cool_c"],
            b["heat_c"],
            b["supply_c"],
            b["heat_supply_c"],
        ),
        "Humidity ratios    /    outdoors %.4f, occupied %.4f and supply %.4f kg/kg dry air. Pressure %.0f Pa."
        % (b["summer_w"], b["room_w"], b["supply_w"], b["pressure_pa"]),
        "Fabric    /    %.0f%% glass, %.1f W/m2 net glass gain, %.2f air changes per hour infiltration."
        % (100 * b["glazing"], b["solar_w_m2_glass"], b["ach"]),
        "Trial U values in W/m2K    /    wall %.2f, glass %.2f, roof %.2f, floor %.2f. Base slab checked against outdoor air."
        % (b["u_wall"], b["u_glass"], b["u_roof"], b["u_floor"]),
        "Internal gains %.1f sensible and %.1f latent W/m2. Ventilation floor %.2f L/s/m2. Thermal flow margin %.0f%%."
        % (*b["profiles"][m["use"]], 100 * (b["margin"] - 1)),
        "Darcy and Colebrook    /    roughness %.3f mm, K %.2f per run, unit %.0f and %.0f Pa, terminals %.0f Pa, fan efficiency %.0f%%."
        % (
            b["roughness_mm"],
            b["exit_k"],
            *b["unit_pa"],
            b["terminal_pa"],
            100 * b["fan_eff"],
        ),
        "Pressure budget %.2f Pa, protected reserve %.2f Pa. Net supply / extract limits %.2f / %.2f Pa. %s"
        % (
            b["fan_budget_pa"],
            b.get("fan_reserve_pa", 0),
            r["limits_pa"]["S"],
            r["limits_pa"]["E"],
            "Curve source in brief." if "fan_curves" in b else "No fan curve verified.",
        ),
        "Source methods    /    ht by Caleb Bell, PsychroLib contributors, fluids and Wenta by Bartlomiej Tokarzewski. See the source notices.",
        "Check measured heights, shaft fire separation, roof structure, weather recirculation, service clearances and final product data.",
        "Revit review    /    %d recorded warnings. Refer to reopened.json for affected objects and host messages."
        % len(r["alerts"]),
    ]
    for j, s in enumerate(lines):
        text(36, 132 + j * 23, s, 10)
    text(36, 403, "SHA-256    /    input and issued files", 13, navy, True)
    for j, (tag, value) in enumerate(hashes.items()):
        text(36, 427 + j * 17, tag + "    /    " + value, 8.5)
    count = c.getPageNumber()
    c.save()
    return count
