"""Stage-limited report generated after a shared-air RVT and its DWGs reopen."""

from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from pypdf import PdfReader
from .bank_rooms import PANELS
from .bank_sheet import pairs


def coverage_plot(canvas, model, key, r, b):
    """Plot the actual tested point lattice. Leave the column footprint unfilled by air."""
    from bsa.field import spaces
    from .bank_columns import screen
    from .bank_rooms import conditions

    room = next(z for z in model["zones"] if z["key"] == key)
    visible = screen(room, spaces.parse(model)[room["floor"]], conditions(b))
    native = r["column_check"]["native"]
    points = visible.points
    covered = visible.nearest(native["supply"]) <= r["terminal"]["throw_m"]
    if int(covered.sum()) != native["covered"]:
        raise ValueError("Column map differs from reopened throw check " + key)
    x, y, u, v = spaces.polygon(room).bounds
    scale = min(231 / (u - x), 173 / (v - y))

    def xy(a, c):
        return 157 + scale * (a - (x + u) / 2), 275 + scale * (c - (y + v) / 2)

    canvas.saveState()
    canvas.setLineWidth(0.65)
    canvas.setStrokeColor(HexColor("#14354A"))
    canvas.rect(*xy(x, y), scale * (u - x), scale * (v - y))
    for mask, color in ((covered, "#087C76"), (~covered, "#BA561C")):
        canvas.setFillColor(HexColor(color))
        path = canvas.beginPath()
        half = 0.047 * scale
        for a, c in points[mask]:
            px, py = xy(a, c)
            path.rect(px - half, py - half, half * 2, half * 2)
        canvas.drawPath(path, stroke=0, fill=1)
    import shapely as sh

    canvas.setFillColor(HexColor("#334C59"))
    for polygon in sh.get_parts(visible.obstacles.intersection(spaces.polygon(room))):
        if polygon.geom_type != "Polygon":
            continue
        path = canvas.beginPath()
        for ring in (polygon.exterior, *polygon.interiors):
            path.moveTo(*xy(*ring.coords[0]))
            for coord in ring.coords[1:]:
                path.lineTo(*xy(*coord))
            path.close()
        canvas.drawPath(path, stroke=0, fill=1)
    canvas.setLineWidth(1.4)
    canvas.setFillColor(HexColor("#FFFFFF"))
    for a, c in native["supply"]:
        canvas.circle(*xy(a, c), 4.2, fill=1)
    canvas.restoreState()


def publish(path, m, b, plan, live, hashes):
    canvas = Canvas(path if hasattr(path, "write") else str(path), pagesize=(842, 595))
    canvas.setTitle("Air service study | " + m["building"])
    canvas.setAuthor("Building Services BIM Agent")
    navy = "#14354A"
    ink = "#334C59"
    teal = "#006C66"
    warning = "#933C1D"
    checks = []
    pages = 0

    def text(x, y, value, size=10, bold=False, color=ink):
        font = "Helvetica-Bold" if bold else "Helvetica"
        value = str(value)
        if x + canvas.stringWidth(value, font, size) > 815:
            raise ValueError("Report field too wide " + value[:60])
        canvas.setFillColor(HexColor(color))
        canvas.setFont(font, size)
        canvas.drawString(x, 595 - y, value)

    def page(title, note):
        nonlocal pages
        if pages:
            canvas.showPage()
        pages += 1
        text(
            36,
            35,
            m["building"]
            + "    /    "
            + m["ifc_scope"]["storey"]
            + "    /    AIR SYSTEMS",
            10,
            True,
            teal,
        )
        text(666, 35, "FOR DESIGN REVIEW", 10, True, warning)
        text(36, 72, title, 23, True, navy)
        text(36, 96, note)
        text(36, 567, m["credit"], 8)
        text(776, 567, "%02d" % pages, 10, True, teal)

    def row(y, cols, values, head=False):
        if head:
            canvas.setFillColor(HexColor("#E6F0F0"))
            canvas.rect(34, 595 - y - 6, 774, 20, stroke=0, fill=1)
        for x, t in zip(cols, values, strict=True):
            text(x, y, t, 9, head, navy if head else ink)

    def metric(x, tag, val):
        text(x, 133, tag, 9, True, teal)
        text(x, 161, val, 16, True, navy)
        checks.append(val)

    banks = live["banks"]
    units = {r["id"]: r for r in b["shared_air"]["units"]}
    rooms = [(v, k, r) for v in banks for k, r in v["rooms"].items()]
    plants = [v["performance"]["plant"] for v in banks]
    p = b["loads"]
    air = b["shared_air"]
    mixed = "return_air" in air

    def total(k):
        return sum(t[k] for t in plants)

    page(
        "Shared supply and extract",
        (
            "Mixed air with sensible recovery    /    Reopened design points    /    "
            if mixed
            else "Full outdoor air with sensible recovery    /    Reopened design points    /    "
        )
        + m["source"],
    )
    minimum = sum(r["duty"]["program"]["outdoor_lps"] for _, _, r in rooms)
    metric(36, "SUPPLY AND EXTRACT EACH", "%.0f m3/h" % total("q"))
    metric(231, "COOLING COILS", "%.2f kW thermal" % total("cooling_coil_kw"))
    metric(426, "FROST BYPASS", "%.2f kW thermal" % total("frost_bypass_heat_kw"))
    metric(
        621,
        "PRIMARY AHU FANS" if "separate_exhaust" in live else "BOTH FAN SYSTEMS",
        "%.3f kW electric" % sum(sum(t["fan_electric_kw"]) for t in plants),
    )
    cols = [40, 116, 205, 288, 395, 500, 606, 712]
    row(
        199,
        cols,
        [
            "UNIT",
            "TARGET",
            "ROOMS",
            "m3/h",
            "S / E Pa",
            "COIL kW",
            "BYPASS kW",
            "DRAIN kg/h",
        ],
        True,
    )
    for j, (bank, t) in enumerate(zip(banks, plants, strict=True)):
        row(
            223 + 21 * j,
            cols,
            [
                "AH" + bank["tag"],
                bank["unit"],
                len(bank["rooms"]),
                "%.0f" % t["q"],
                "%.1f / %.1f" % tuple(t["static_pa"]),
                "%.2f" % t["cooling_coil_kw"],
                "%.2f" % t["frost_bypass_heat_kw"],
                "%.2f" % t["condensate_kg_h"],
            ],
        )
    text(36, 365, "Design consequences", 15, True, navy)
    for i, line in enumerate(
        [
            "%d selected spaces, %d excluded. The project outdoor minimum totals %.2f L/s. All-air cooling requires %.2f times that rate."
            % (
                len(rooms),
                m["ifc_scope"]["counts"]["excluded"],
                minimum,
                total("q") / 3.6 / minimum,
            ),
            "Outdoor loads enter the coil calculation once. Room loads include infiltration, people and fabric. Design margin %.1f%%."
            % (100 * (p["margin"] - 1)),
            (
                "Outdoor and relief flow %.0f m3/h each. Confirm return eligibility, filtration and internal mixing losses. Annual energy remains open."
                % total("outdoor_m3h")
            )
            if mixed
            else "Check recirculation and lower outside-air alternatives before adoption. Fan electricity is a design point. Annual energy remains open.",
            "%d editable items checked. %d terminal paths to outdoor connections. %d proposed openings measured in the wall reference."
            % (live["checked"], live["traced"], live["openings"]),
            "Loads, cabinet envelopes and operating curves use the brief. Verify product data, external platforms, maintenance access and structural loads.",
            "Confirm field air balance, acoustic paths, frost control, drainage, fire and smoke provisions. This study cannot authorise penetrations.",
        ]
    ):
        if "annual" in live:
            line = line.replace(
                "Annual energy remains open.", "See annual study and M-601."
            )
        text(36, 393 + 25 * i, line, 10, False, warning if i in (2, 5) else ink)

    if correction := plan.get("route_correction"):
        from textwrap import wrap

        page(
            "Routing change after coordination",
            "Design estimates for the rejected arrangement and the coordinated networks. The rejected arrangement was never issued.",
        )
        cols = [36, 313, 480, 646]
        row(143, cols, ["Design quantity", "Rejected", "Selected", "Difference"], True)
        labels = [
            "Supply air (m3/h)",
            "Installed capacity (m3/h)",
            "Fan input at design duty (W)",
            "Straight duct area (m2)",
            "Straight duct length (m)",
        ]
        values = zip(labels, correction["before_metrics"], plan["metrics"], strict=True)
        for i, (name, old, new) in enumerate(values):
            row(
                172 + i * 24,
                cols,
                [name, "%.3f" % old, "%.3f" % new, "%+.3f" % (new - old)],
            )
        text(36, 320, "Initial conflict", 14, True, navy)
        for i, line in enumerate(wrap(correction["cause"], 98)):
            text(36, 347 + 16 * i, line, 10, False, warning)
            checks.append(line)
        text(36, 426, "Selected routes", 14, True, navy)
        changed = [
            str(j)
            for j, (a, b_) in enumerate(
                zip(correction["before"], correction["after"], strict=True), 1
            )
            if a != b_
        ]
        for i, line in enumerate(
            wrap("Changed room groups " + ", ".join(changed), 110)
        ):
            text(36, 450 + i * 16, line)
        text(
            36,
            498,
            "The search retained feasible local groupings and checked them together. See plan.json for both selections.",
        )
        text(
            36,
            521,
            "Check working space, weather conditions, insulation and opening approvals before installation.",
            10,
            False,
            warning,
        )

    for bank, key, r in rooms:
        c = r.get("column_check")
        if c is None:
            continue
        page(
            "Column clearance and throw    /    " + key,
            "AH"
            + bank["tag"]
            + "    /    Paired supply and extract. Locations follow the surveyed room axes. See M-101 for the selected layout.",
        )
        metric(36, "ROOM SUPPLY", "%.1f L/s" % r["flow_lps"])
        metric(232, "SELECTED", "%d x %s" % (r["count"], r["terminal"]["model"]))
        metric(427, "VISIBLE COVERAGE", "%.2f%%" % (100 * r["coverage"]))
        metric(621, "BRANCH GAP", "%.1f mm" % (1000 * r["column_gap_m"]))
        controls = c["original"]
        if controls:
            before = (
                "Ignoring columns gave %d x %s at %.1f L/s total. On the actual plan this layout has %.1f mm separation and %.2f%% visible coverage."
                % (
                    controls["count"],
                    controls["model"],
                    controls["flow_lps"],
                    1000 * controls["gap_m"],
                    100 * controls["visible"],
                )
            )
        else:
            before = "The original search without columns found no qualifying layout at this design temperature."
        text(36, 197, before, 10, False, warning)
        checks.append(before)
        cols = [292, 407, 507, 605, 717]
        row(
            224,
            [39, *cols],
            [
                "T50 SCREEN    /    120 mm GRID",
                "CONFIGURATION",
                "TESTED SITES",
                "CLEAR SITES",
                "BEST SAMPLED",
                "QUALIFIED",
            ],
            True,
        )
        coverage_plot(canvas, m, key, r, b)
        for i, (name, test) in enumerate(c["comparisons"].items()):
            cov = test["best_coverage"]
            row(
                247 + i * 19,
                cols,
                [
                    name,
                    test["locations"],
                    test["clear"],
                    "No duty" if cov is None else "%.2f%%" % (100 * cov),
                    test["qualified"],
                ],
            )
        text(39, 424, "In reach", 9, True, teal)
        text(100, 424, "Beyond", 9, True, warning)
        text(155, 424, "Column", 9, True, ink)
        text(213, 424, "Air outlet", 9, True, navy)
        text(
            292,
            422,
            "Each site is a paired layout. Coverage precedes the room temperature check.",
            9,
        )
        text(
            292,
            436,
            "No duty means no rate passed the initial location and product checks.",
            9,
        )
        text(
            36,
            463,
            "Reopened outlet duties reach %d of %d grid points against a %.1f%% target. The project requires %.1f mm projected clearance."
            % (
                r["covered_points"],
                c["grid_points"],
                100 * b["limits"]["minimum_coverage"],
                1000 * c["minimum_gap_m"],
            ),
        )
        text(
            36,
            483,
            "Columns block straight paths in plan. The grid excludes %.3f m2 of full-height structure. The load calculation retains the supplied room area."
            % c["footprint_m2"],
        )
        text(
            36,
            503,
            "Survey references    /    "
            + ", ".join(c["columns"][:10])
            + ("    /    Full list in plan.json" if len(c["columns"]) > 10 else ""),
        )
        text(
            36,
            528,
            "Horizontal isothermal throw is a design screen. Verify air balance, obstructions, noise and occupied comfort on site.",
            10,
            False,
            warning,
        )

    if "annual" in live:
        from . import bank_annual_report

        bank_annual_report.pages(
            page, text, row, metric, checks, m, b, live, teal, warning
        )

    if mixed:
        page(
            "Outside air and internal recirculation",
            "Equal reference density. E returns room air to the unit. Only the balanced outdoor and relief streams pass through heat recovery.",
        )
        cols = [40, 116, 208, 307, 404, 509, 616, 721]
        row(
            130,
            cols,
            [
                "UNIT",
                "TOTAL",
                "OA / EA",
                "RECIRC",
                "OA SHARE",
                "GOVERNING",
                "MIXED C",
                "g/kg",
            ],
            True,
        )
        for i, bank in enumerate(banks):
            profile = bank["network"]["air_balance"]
            plant = bank["performance"]["plant"]
            row(
                154 + i * 21,
                cols,
                [
                    "AH" + bank["tag"],
                    "%.0f" % plant["q"],
                    "%.0f" % profile["outdoor_m3h"],
                    "%.0f" % profile["recirculated_m3h"],
                    "%.2f%%" % (profile["oa_fraction"] * 100),
                    profile["critical"],
                    "%.2f" % plant["summer_entering_c"],
                    "%.3f" % (1000 * plant["mixed_w"]),
                ],
            )
        text(
            36,
            294,
            "All flows above in m3/h. Use the largest room outdoor fraction in each group. Verify minimum outdoor air in operation.",
            10,
            False,
            warning,
        )
        text(36, 321, air["return_air"]["source"], 9)
        for i, s in enumerate(
            [
                "Mixing uses dry-air mass, moisture and enthalpy balance. The internal bypass has no separate pressure allowance.",
                "Unit pressure targets must include dampers, filtration and heat recovery at the selected fractions. Both fans move the full room duty.",
                "Assumes no heat gain from the return fan. Summer latent recovery is zero. Winter heating is a sensible-only estimate.",
                "Check cross-contamination, leak paths, pressurisation, fire mode, purge and outdoor intake siting before enabling any return.",
                "Confirm coil turndown, simultaneous reheat, dehumidification and condensate disposal. See the room register for minimum flow.",
                "Air mixing source adapted from python-hvac by Tom Christiaens. See the packaged source notices.",
            ]
        ):
            text(36, 371 + i * 28, s)
    for i in range(0, len(rooms), 17):
        page(
            "Room load and distribution",
            "Sensible, latent and heating peaks in W before margin. Outdoor minimum and total room supply in L/s. Coverage uses the isothermal T50 contour.",
        )
        cols = (
            [40, 95, 148, 191, 231, 295, 351, 410, 470, 534, 592, 641, 733]
            if mixed
            else [40, 98, 152, 205, 249, 327, 400, 473, 534, 607, 661, 741]
        )
        row(
            132,
            cols,
            [
                "ROOM",
                "ZONE",
                "AH",
                "PAX",
                "SENS",
                "LAT",
                "HEAT",
                *(["OA MIN", "OA SET"] if mixed else ["OA"]),
                "AIR",
                "QTY",
                "MODEL",
                "COVER",
            ],
            True,
        )
        for j, (bank, key, r) in enumerate(rooms[i : i + 17]):
            duty = r["duty"]
            use = duty["program"]
            row(
                156 + 20 * j,
                cols,
                [
                    m["ifc_rooms"][r["id"]]["number"],
                    key,
                    bank["tag"],
                    use["people"],
                    *[
                        "%.1f" % duty[v]
                        for v in ["sensible_w", "latent_w", "heating_w"]
                    ],
                    "%.2f" % use["outdoor_lps"],
                    *(
                        ["%.2f" % bank["network"]["air_balance"]["delivered_lps"][key]]
                        if mixed
                        else []
                    ),
                    "%.1f" % r["flow_lps"],
                    r["count"],
                    r["terminal"]["model"],
                    "%.1f%%" % (100 * r["coverage"]),
                ],
            )
        text(
            36,
            505,
            "Peak cooling uses %.1f C outside and %.1f C indoors. Peak heating uses %.1f C outside and %.1f C indoors."
            % (p["hot_c"], p["cool_c"], p["cold_c"], p["heat_c"]),
        )
        text(
            36,
            529,
            "Assessed against the project brief only. Room air speed, stratification, occupied comfort and actual delivery need verification.",
            10,
            False,
            warning,
        )

    if "filter_loading" in air:
        from . import bank_filter

        bank_filter.pages(banks, page, text, row, warning)

    for bank in banks:
        metrics = bank["performance"]
        case = units[bank["unit"]]
        tag = "AH" + bank["tag"]
        page(
            tag + "    /    Operating points and changes",
            "%.1f C cooling and %.1f C heating sizing limits. Common supply temperature reset at constant volume."
            % (bank["supply_c"], bank["heat_supply_c"]),
        )
        cols = [40, 154, 279, 402, 528, 666]
        row(
            132,
            cols,
            ["SIDE", "INDEX", "BEFORE Pa", "FINAL Pa", "NET LIMIT Pa", "FAN INPUT kW"],
            True,
        )
        for i, s in enumerate("SE"):
            t = metrics["sides"][s]
            row(
                156 + 21 * i,
                cols,
                [
                    s,
                    t["critical"],
                    "%.2f" % bank["revision"]["initial_pa"][s],
                    "%.2f" % t["required_pa"],
                    "%.2f" % metrics["limits_pa"][s],
                    "%.3f" % metrics["plant"]["fan_electric_kw"][i],
                ],
            )
        text(
            36,
            208,
            "Project reserve %.1f Pa. Unit %s under %s inputs, up to %.0f m3/h, %.1f kW cooling, %.1f kW heating."
            % (
                air["fan_reserve_pa"],
                case["id"],
                case["basis"],
                case["limits_m3h"],
                case["cooling_kw"],
                case["heat_kw"],
            ),
        )
        text(36, 228, case["source"], 9, False, warning)
        row(
            263,
            cols,
            [
                "COINCIDENCE",
                "COOL SAT C",
                "HEAT SAT C",
                "COOL DEV K",
                "HEAT DEV K",
                "LIMIT K",
            ],
            True,
        )
        for i, (point, control) in enumerate(bank["controls"].items()):
            row(
                286 + 20 * i,
                cols,
                [
                    "With margin" if point == "design" else "Peak",
                    *[
                        "%.2f" % control[t][k]
                        for k in ("supply_c", "deviation_k")
                        for t in ("cooling", "heating")
                    ],
                    "%.2f" % air["peak_tolerance_k"],
                ],
            )
        text(
            36,
            338,
            "Steady heating balance includes %.1f W local heat with margin and %.1f W at peak. Check controller and coil performance."
            % tuple(
                sum(c["heating"]["branch_w"].values())
                for c in bank["controls"].values()
            )
            if "branch_w" in bank["controls"]["design"]["heating"]
            else "Temperature deviations are steady heat-balance estimates at coincident loads. Validate part-load diversity and controls.",
        )
        heights = bank["heights"]
        text(36, 372, "Set-out and balance", 14, True, navy)
        text(
            36,
            397,
            "Lowered %.1f mm for opening %s. Residual wall head %.1f mm. Minimum finished clearance under supply faces %.3f m."
            % (
                1000 * heights["shift_m"],
                heights["duct"],
                1000 * heights["head_m"],
                min(r["free_m"] for r in bank["rooms"].values()),
            ),
        )
        updates = bank["airflow_changes"]
        text(
            36,
            420,
            "Winter flow revisions in L/s    /    "
            + (
                "    ".join(
                    "%s %.1f to %.1f" % (v["key"], v["before_lps"], v["after_lps"])
                    for v in updates
                )
                or "None"
            ),
            9,
        )
        changes = bank["revision"]["changes"]
        text(
            36,
            444,
            "Bore changes in mm at fixed duties    /    %d segments" % len(changes),
        )
        for i in range(0, len(changes), 6):
            text(
                36,
                466 + i // 6 * 19,
                "     ".join(
                    "%s   %.0f to %.0f" % (v["duct"], v["before_mm"], v["after_mm"])
                    for v in changes[i : i + 6]
                ),
                9,
            )
        text(
            36,
            537,
            "Verify AHU performance at the specified pressure basis. The area and pressure calculations exclude the joint bodies.",
            9,
            False,
            warning,
        )

    rows = list(pairs(m, live))
    for offset in range(0, len(rows), 17):
        page(
            "Terminal checks",
            "S / E values follow supply and extract order. Pressure includes unit, weather path, duct, local and terminal losses before balancing.",
        )
        cols = [40, 105, 165, 226, 306, 370, 429, 477, 589, 691]
        row(
            131,
            cols,
            [
                "PAIR",
                "ROOM",
                "m3/h",
                "D mm",
                "T50 m",
                "FACE Pa",
                "NC",
                "PATH Pa",
                "TRIM Pa",
                "ZETA",
            ],
            True,
        )
        for j, (bank, room, mark, r, d, other) in enumerate(rows[offset : offset + 17]):
            t = r["terminal"]
            sides = bank["performance"]["sides"]
            row(
                154 + j * 20,
                cols,
                [
                    mark,
                    room,
                    "%.0f" % d["q"],
                    "%g" % d["mm"],
                    "%.2f" % t["throw_m"],
                    "%.1f" % t["face_pa"],
                    t["nc_bound"],
                    *[
                        "%.2f / %.2f" % tuple(sides[s][field][s + mark] for s in "SE")
                        for field in ("path_pa", "balance_pa", "balance_zeta")
                    ],
                ],
            )
        text(
            36,
            507,
            "NC indicates the upper catalogue point for one diffuser with 10 dB room absorption. Check combined sound and attenuators.",
        )
        text(
            36,
            529,
            "Zeta uses the local branch velocity pressure. Specify and commission dampers. Verify plenum losses and field throws.",
            10,
            False,
            warning,
        )

    ducts = sorted(
        (k, d) for bank in banks for k, d in bank["network"]["ducts"].items()
    )
    if "separate_exhaust" in live:
        from . import bank_exhaust_sheet

        bank_exhaust_sheet.pages(live, page, text, row, checks)
        ducts.extend(
            sorted(
                (k, d)
                for c in live["separate_exhaust"]["circuits"].values()
                for k, d in c["network"]["ducts"].items()
            )
        )
    for offset in range(0, len(ducts), 19):
        page(
            "Physical duct register",
            "Reopened circular bores and flow parameters. Lengths between ports. Confirm all unmodelled losses and fabricated sizes.",
        )
        cols = [40, 127, 208, 302, 389, 481, 564, 652, 727]
        row(
            130,
            cols,
            ["DUCT", "SYSTEM", "FROM", "TO", "D mm", "m3/h", "RUN m", "m/s", "LOSS Pa"],
            True,
        )
        for i, (k, d) in enumerate(ducts[offset : offset + 19]):
            row(
                154 + i * 20,
                cols,
                [
                    k,
                    d["circuit"],
                    d["a"],
                    d["b"],
                    "%g" % d["mm"],
                    "%.0f" % d["q"],
                    "%.3f" % d["m"],
                    "%.2f" % d["velocity_ms"],
                    "%.2f" % d["pa"],
                ],
            )
            checks.append(k)
    if "measurement_plan" in live:
        from . import bank_schematic

        bank_schematic.pages(live["measurement_plan"], page, text, row, checks)
    if "condensate" in live:
        from . import bank_drain

        bank_drain.pages(live, page, text, row, checks)
    if "heat_rejection" in live:
        from . import bank_dx_sheet

        bank_dx_sheet.pages(live, page, text, row, checks)
    selection = m["ifc_scope"].get("selection")
    if selection:
        from bsa.split_system import storey_choice

        storey_choice.pages(selection, page, row, text)
    if "system_choice" in m["ifc_scope"]:
        from . import system_choice

        system_choice.pages(m, live, page, text, row, checks)
    if "revision" in live:
        from . import bank_revision_tables

        bank_revision_tables.pages(live["revision"], page, row, text, checks)
    page(
        "Sources and file identity",
        "Use the input hashes to recover the exact project conditions, scope and overrides. Equipment identifiers are local to the brief.",
    )
    text(36, 137, b["room_program"]["source"])
    text(36, 159, air["availability"])
    text(
        36,
        181,
        "Titus OMNI    /    24 in module, nominal round necks of 8 or 10 inches. Horizontal isothermal throw. Lay-in border 3.",
    )
    for i, field in enumerate(("performance", "drawing")):
        text(36, 206 + i * 43, PANELS["OMNI8"][field], 9, True, teal)
        text(36, 223 + i * 43, PANELS["OMNI8"][field + "_sha256"], 9)
    text(
        36,
        298,
        "Design methods include the BSA adaptations of OpenStudio Standards, Wenta, ht, PsychroLib and fluids. See source notices.",
        9,
    )
    if any("boundary_source" in r for r in m["ifc_rooms"].values()):
        from bsa.split_system.wall_cells import NOTE

        text(36, 319, NOTE, 9, True, warning)
        checks.append(NOTE)
    text(36, 346, "SHA-256    /    Inputs and reopened deliverables", 15, True, navy)
    pitch = min(21, 162 / max(1, min(len(hashes), 13) - 1))
    for j, (k, v) in enumerate(hashes.items()):
        y = 377 + pitch * j
        if j >= 13:
            offset = (j - 13) % 19
            if offset == 0:
                page(
                    "File identity    /    Continued",
                    "SHA-256 of the remaining issued evidence and native sheets.",
                )
            y = 140 + 21 * offset
        text(36, y, k, 9, True)
        text(140, y, v, 9)
        checks.append(v)
    canvas.save()
    reader = PdfReader(path)
    contents = " ".join(p.extract_text() for p in reader.pages)
    if selection:
        storey_choice.verify(contents, selection)
    if len(reader.pages) != pages or not all(item in contents for item in checks):
        raise ValueError("Air report readback")
    return pages
