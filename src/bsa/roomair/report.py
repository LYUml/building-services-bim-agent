"""A compact room-level audit of the reopened design. All values from the actual run."""

from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from .annual import METERS


def publish(file, m, b, rooms, rows, perf, hashes, alerts, coordination=None):
    from bsa.split_system.terminals import drop_label
    c = Canvas(str(file), pagesize=(842, 595))
    c.setTitle("Room conditioning | " + str(m["building"]))
    c.setAuthor("Building Services BIM Agent")
    ink = "#12384A"
    quiet = "#455F6A"
    sea = "#04746A"
    rust = "#A04120"
    number = 0

    def txt(x, y, t, h=10, color=quiet, strong=False, limit=805):
        face = "Helvetica-Bold" if strong else "Helvetica"
        value = str(t)
        width = c.stringWidth(value, face, h)
        if width > limit - x:
            h = h * (limit - x) / width
        if h < 5.8:
            raise ValueError("Report text overflows " + value[:32])
        c.setFont(face, h)
        c.setFillColor(HexColor(color))
        c.drawString(x, 595 - y, value)

    def rect(x, y, w, h, color):
        c.setFillColor(HexColor(color))
        c.rect(x, 595 - y - h, w, h, stroke=0, fill=1)

    def page(title, sub):
        nonlocal number
        if number:
            c.showPage()
        number += 1
        txt(
            36,
            32,
            "BUILDING SERVICES     /     AIR CONDITIONING                                              BUILDING  "
            + str(m["building"]),
            10,
            sea,
            True,
        )
        txt(685, 32, "DESIGN REVIEW", 10, rust, True)
        txt(36, 68, title, 25, ink, True)
        txt(36, 89, sub)
        rect(36, 554, 770, 1, "#ACC3C9")
        txt(
            36,
            574,
            "BSA     /     Room conditioning       |       Model-based comparison       |       Verify site and product constraints before selection",
            9,
        )
        txt(770, 574, "%02d" % number, 10, ink, True)

    def row(y, xs, values, bold=False):
        if bold:
            rect(36, y - 14, 770, 21, "#E6F1F0")
        for x, end, v in zip(xs, xs[1:] + [806], values, strict=True):
            txt(x, y, v, 9.5, ink if bold else quiet, bold, end - 5)

    s = b["simulation"]
    base = perf["base"]
    lz = b["loads"]
    lim = b["limits"]

    def comfortable(z):
        return all(z[c]["status"] == "pass" for c in ("comfort", "sensitivity"))

    def passing(r):
        return sum(comfortable(z) for z in r["zones"].values())

    page(
        "Room performance and control choice",
        "Selected occupied rooms with separate WC exhaust. WC thermal loads and field performance remain outside this simulation."
        if "sanitary" in perf.get("balanced_ventilation", {})
        else "Dedicated ventilation and separate recirculation in the selected rooms. Wet areas need separate design."
        if "balanced_ventilation" in perf
        else "Occupied rooms only. Existing ventilation and wet areas remain outside the proposed recirculation systems.",
    )
    for x, label, kpi in [
        (36, "CONDITIONED AREA", f"{base['area_m2']:.1f} m2"),
        (242, "ELECTRICITY", f"{base['total_kwh']:.1f} kWh"),
        (
            446,
            "HVAC AT FIXED COP" if "electricity_basis" in base else "SPACE HVAC",
            f"{base['hvac_kwh']:.1f} kWh",
        ),
        (
            645,
            "COMFORT AT BOTH SPEEDS",
            f"{passing(base)} / {len(base['zones'])} rooms",
        ),
    ]:
        txt(x, 133, label, 9, sea, True)
        txt(x, 162, kpi, 18, ink, True)
    xs = [41, 224, 299, 376, 460, 553, 637, 724]
    row(
        204,
        xs,
        [
            "Annual test",
            "Heat C",
            "SHGC",
            "HVAC kWh",
            "Total kWh",
            "kWh/m2",
            "Comfort",
            "Warnings",
        ],
        True,
    )
    for i, (name, title) in enumerate(
        [
            ("reference", "Reference control"),
            *([("initial", "Control only")] if "initial" in perf else []),
            (
                "base",
                "Targeted glazing"
                if "initial" in perf
                else "Control and glazing"
                if base.get("solar_targets")
                else "Proposed control",
            ),
            ("alternative", "All windows at lower SHGC"),
        ]
    ):
        v = perf[name]
        row(
            230 + i * 24,
            xs,
            [
                title,
                "By room" if v.get("room_heat_c") else v["heat_c"],
                "Mixed" if v.get("solar_targets") else v["shgc"],
                f"{v['hvac_kwh']:.1f}",
                f"{v['total_kwh']:.1f}",
                f"{v['eui_kwh_m2']:.1f}",
                f"{passing(v)} / {len(base['zones'])}",
                len(v["warnings"]),
            ],
        )
    txt(
        36,
        334 if "initial" in perf else 319,
        (
            f"Control only   {perf['control_change_kwh']:+.1f} kWh/year    |    Targeted glazing   {perf['refinement']['change_kwh']:+.1f}    |    Extending to all windows   {perf['change_kwh']:+.1f}"
            if "initial" in perf
            else f"Controls and selected glazing   {perf['control_change_kwh']:+.1f} kWh/year     |     Extending to all windows   {perf['change_kwh']:+.1f} kWh/year"
            if base.get("solar_targets")
            else f"Control change   {perf['control_change_kwh']:+.1f} kWh/year          |          Glazing change at proposed settings   {perf['change_kwh']:+.1f} kWh/year"
        ),
        13,
        sea,
        True,
    )
    from bsa.split_system import indoor_height

    txt(36, 360, "Review before equipment release", 14, ink, True)
    if perf.get("project_frame"):
        from .frame import note

        txt(36, 531, note(perf["project_frame"]), 10, sea, True)
    fail = [t["key"] for t in rows if not t["geometry_screen"]]
    reach_text = "Design flow reach review     " + (", ".join(fail) or "No design-flow reach flags")
    if "distribution" in perf:
        from bsa.split_system import distribution

        fail = [key for key, t in perf["distribution"].items() if t["review"]]
        reach_text = distribution.summary(perf["distribution"])
    unset = [
        k
        for k, z in base["zones"].items()
        if not z["unmet_pass"] or not comfortable(z)
    ]
    for i, line in enumerate(
        [
            reach_text,
            "Review unmet hours or comfort at either speed     "
            + (
                ", ".join(unset)
                or "All rooms within project control and awake-hour limits"
            ),
            f"Reopened model     {len(rows)} independent units, {2 * len(rows)} terminals, {2 * len(rows)} ducts. Recorded native notices   {len(alerts)}.",
            indoor_height.summary(perf["indoor_height"]) if "indoor_height" in perf else
            "Indoor units are connector envelopes. Confirm coil capacity at site conditions, filter loading, access, noise and the actual fan curve.",
            "Check refrigerant concentration, drainage, outdoor siting, fresh air, acoustics, fire separation and structure before detailed design.",
            "Room-average comfort cannot establish local draft, stratification, short circuiting or sleep quality. Field measurements remain necessary.",
            "Annual electricity includes the two balanced ventilation fans for each room. Confirm actual outdoor supply and efficiency."
            if "room_program" in b else
            "The comparison uses a generic cycling DX unit. Consumption excludes unserved areas, hot water and existing ventilation equipment.",
        ]
    ):
        txt(
            36,
            386 + i * 22,
            line,
            10,
            rust if (i == 0 and fail or i == 1 and unset or i == 3 and "indoor_height" in perf) else quiet,
        )
    grouped = any("zone_key" in t for t in rows)
    if grouped:
        from bsa.split_system import parallel

        parallel.pages(rows, b, page, row, txt, ink, rust)
    for block in range(0, len(rooms), 13):
        chunk = list(zip(rooms, rows, strict=True))[block : block + 13]
        page(
            "Equipment selection and air delivery",
            "Loads in thermal W. Supply and return are equal. T50 is the horizontal isothermal distance to 50 ft/min, approximately 0.254 m/s.",
        )
        xs = [40, 86, 176, 251, 318, 380, 439, 497, 568, 642, 720]
        row(
            125,
            xs,
            [
                "Circuit" if grouped else "Room",
                "Source area",
                "Indoor",
                "Outdoor",
                "Sens W",
                "Lat W",
                "Heat W",
                "Flow L/s",
                "D mm",
                "ESP Pa",
                "Spare Pa",
            ],
            True,
        )
        for j, (r, t) in enumerate(chunk):
            row(
                148 + 18 * j,
                xs,
                [
                    r["key"],
                    r["id"],
                    t["indoor"],
                    t["outdoor"],
                    round(t["sensible_w"]),
                    round(t["latent_w"]),
                    round(t["heating_w"]),
                    t["q_lps"],
                    t["diameter_mm"],
                    f"{t['external_pa']:.2f}",
                    f"{t['spare_pa']:.2f}",
                ],
            )
        txt(
            36,
            393,
            f"Capacity includes a {(lz['margin'] - 1) * 100:.0f}% margin on total, sensible, latent and heating duties. Latent capacity uses UK total less sensible at one point.",
            10,
            ink,
            True,
        )
        txt(
            36,
            420,
            "Heat transfer includes opaque and glazed surfaces, exposed floor and roof, background air exchange, sensible gains and peak solar load.",
        )
        txt(
            36,
            445,
            f"{drop_label(rows)}     |     Minimum clear height   {lim['free_m']} m     |     Max duct speed   {lim['maximum_speed']} m/s     |     Return loss assumed   {lim['return_pa']} Pa",
        )
        txt(
            36,
            470,
            "ESP uses straight round duct friction, combined local losses, diffuser total pressure and an assumed return allowance. Verify at the selected speed.",
        )
        txt(
            36,
            495,
            "Circuit keys map to U indoor, S supply, R return and BS / BR ducts by numeric suffix. See the room allocation table."
            if grouped
            else "Room keys map to U indoor, S supply, R return and BS / BR ducts by numeric suffix. Revit room numbers and sheet callouts use the same keys.",
        )
        txt(
            36,
            520,
            "Daikin UK UKEPLEN21-1022B p.2    /    Titus ceiling diffusers as scheduled    /    See project brief and diffuser checks."
            if any(t.get("terminal", "TMRA") != "TMRA" for t in rows)
            else "Daikin UK UKEPLEN21-1022B p.2    /    Titus TMRA F69 p.1    /    Conditions and original page hashes in the project brief.",
            10,
            sea,
            True,
        )
        page(
            "Reach and occupied hours",
            "Reach by circuit sector. Comfort and unmet hours apply to the whole room and repeat for each circuit. Count each thermal room once."
            if grouped
            else "PMV percentiles are calculated over valid awake hours. Missing hours count against the target. The sensitivity case changes relative speed only.",
        )
        xs = [40, 87, 137, 187, 249, 316, 384, 508, 573, 642, 710, 762]
        row(
            125,
            xs,
            [
                "Zone",
                "T50 m",
                "Far m",
                "Cover",
                "Target",
                "Faster",
                "PMV 5 / 50 / 95",
                "PPD 95",
                "Unmet h",
                "RH out h",
                "N/A h",
                "Flag",
            ],
            True,
        )
        for j, (r, t) in enumerate(chunk):
            k = r["key"]
            v = base["zones"][r.get("zone_key", k)]
            ct = v["comfort"]
            row(
                148 + 18 * j,
                xs,
                [
                    k,
                    f"{t['t50_m']:.2f}",
                    f"{t['max_distance_m']:.2f}",
                    f"{100 * t['coverage']:.1f}%",
                    f"{ct['fraction'] * 100:.1f}%",
                    f"{v['sensitivity']['fraction'] * 100:.1f}%",
                    " / ".join(f"{x:.2f}" for x in ct["pmv_p05_p50_p95"])
                    if ct["pmv_p05_p50_p95"]
                    else "N/A",
                    f"{ct['ppd_p95']:.1f}%" if ct["ppd_p95"] else "N/A",
                    round(v["unmet_heating_h"] + v["unmet_cooling_h"], 2),
                    v["awake_rh_outside_30_70_h"],
                    ct["unavailable_hours"],
                    "CHK" if k in fail or r.get("zone_key", k) in unset else "OK",
                ],
            )
        for j, line in enumerate(
            [
                f"Plan screen     T50 / farthest vertex   {lim['min_t50_ratio']} to {lim['max_t50_ratio']}     |     Visible 120 mm grid coverage at least {lim['minimum_coverage'] * 100:g}%     |     No extrapolation",
                f"Awake test     |PMV| <= {s['pmv_limit']} and PPD <= {s['ppd_limit']}% during at least {s['comfort_fraction'] * 100:g}% of {len(s['awake_hours']) * 365} hours     |     "
                + ("Occupied unmet " if "operation" in base else "Unmet ")
                + f"heating and cooling limited to {s['unmet_h_limit']} h/year",
                f"Relative speed   {s['vr_ms']} and {s['sensitivity_ms']} m/s     |     Activity   {s['met']} met     |     May to September   {s['summer_clo']} clo     |     Other months   {s['winter_clo']} clo",
                "RH out shows awake hours outside 30 to 70 percent humidity as a diagnostic. The task has no humidification or dehumidification criterion.",
                "Hour-ending local times   "
                + ", ".join(map(str, s["awake_hours"]))
                + "     |     PMV and PPD adapted from pythermalcomfort, Federico Tartarini, MIT.",
                "T50 covers visible room points within catalogue radius. Verify non-isothermal flow, occupied velocities, return position and low speed operation.",
            ]
        ):
            txt(36, 391 + 25 * j, line, 10, sea if j == 0 else quiet, j == 0)
        if all(len(t["speed_checks"]) == 3 for _, t in chunk):
            page(
                "Fan speed sensitivity",
                "Reopened terminal positions held fixed. Each cell shows flow in L/s, T50 in m, covered area in percent and required external static pressure in Pa.",
            )
            xs = [41, 97, 284, 471, 661]
            row(125, xs, ["Room", "Low", "Medium", "High", "Check before use"], True)
            for j, (_, t) in enumerate(chunk):
                taps = t["speed_checks"]

                def tap(q):
                    return (
                        f"{q['q_lps']}   /   {q['t50_m']:.2f}   /   {q['coverage'] * 100:.1f}%   /   {q['external_pa']:.1f}"
                        if q["status"] != "review"
                        else "Verify range"
                    )

                bad = [
                    label
                    for label, q in zip(["Low", "Medium", "High"], taps)
                    if q["status"] != "pass"
                ]
                row(
                    148 + 18 * j,
                    xs,
                    [t["key"], *map(tap, taps), ", ".join(bad) or "Confirm fan curve"],
                )
            for j, line in enumerate(
                [
                    "Flagged speeds fall outside the catalogue, pressure or spatial limits. Do not assume the same distribution at reduced speed.",
                    "All speeds require a manufacturer fan curve for the installed filter and plenum. Listed external static is a nominal screening value.",
                    "The annual run uses only the selected operating flow while the unit cycles. This table evaluates alternate steady cooling taps separately.",
                    "Visible plan reach is an isothermal proxy. A room-average comfort score does not establish occupied-zone air speed.",
                ]
            ):
                txt(36, 400 + 27 * j, line, 10, sea if j == 0 else quiet, j == 0)
    page(
        "Electricity by month",
        "Fixed effective COP applied to hourly coil outputs. Heating and cooling show electricity in kWh. See the separate DX sensitivity."
        if "electricity_basis" in base
        else "Proposed controls. Native hourly meters were checked against monthly and annual registers. Heat and cooling columns show electrical input in kWh.",
    )
    xs = [41, 125, 221, 313, 398, 482, 577, 674]
    row(
        125,
        xs,
        [
            "Month",
            "Heating",
            "Cooling",
            "Fans",
            "Lighting",
            "Equipment",
            "Total",
            "Low SHGC total",
        ],
        True,
    )
    for j in range(13):

        def kwh(v, key):
            return f"{(v[key]['kwh'] if j == 12 else v[key]['monthly_kwh'][j]):.1f}"

        row(
            149 + j * 20,
            xs,
            [
                j + 1 if j < 12 else "Year",
                *[kwh(base["meters"], k) for k in METERS[1:] + METERS[:1]],
                kwh(perf["alternative"]["meters"], METERS[0]),
            ],
            j == 12,
        )
    for j, line in enumerate(
        [
            f"Site peak hourly mean   {base['peak_hour_kw']:.2f} kW electric      |      Heating delivered   {sum(v['heating_thermal_kwh'] for v in base['zones'].values()):.1f} kWh thermal      |      Cooling removed   {sum(v['cooling_thermal_kwh'] for v in base['zones'].values()):.1f} kWh thermal",
            s["station"],
            f"EnergyPlus 25.2    /    {base.get('zone_timesteps_per_hour', 4)} zone steps per hour    /    8760 hours    /    {base['completion']}    /    See completion.json, engine.log and eplusout.err.",
            f"Heating COP   {s.get('electricity_basis', {}).get('heating_cop', s['base_heating_cop'])}    |    Cooling COP   {s.get('electricity_basis', {}).get('cooling_cop', s['base_cooling_cop'])}    |    Background   {lz['ach']} ACH    |    Lights   {s['light_w_m2']} W/m2    |    Plug loads   {s['equipment_w_m2']} W/m2",
            "Simplified glazing placement and opaque surfaces. Shared boundaries assumed adiabatic. Existing envelope, occupancy and ventilation require confirmation.",
        ]
    ):
        txt(36, 430 + j * 23, line, 10, sea if j == 0 else quiet, j == 0)
    if any("out of range" in w.lower() for w in base["warnings"]):
        txt(
            36,
            546,
            "Check EnergyPlus rating limits. Out-of-range model inputs make annual savings provisional. See eplusout.err for each affected coil.",
            10,
            rust,
            True,
        )
    if "cooling_basis" in perf:
        from bsa.split_system import rating

        rating.pages(perf, page, row, txt, sea, ink, rust)
    if perf.get("refinement"):
        result = perf["refinement"]
        entries = list(result["zones"].items())
        for offset in range(0, len(entries), 12):
            page(
                "Conditional solar control",
                "Design option. Retain the original heating and cooling setpoints, room duties and equipment. Confirm glazing properties before proceeding.",
            )
            txt(
                36,
                123,
                f"SHGC {s['shgc']:g} to {s['variant_shgc']:g} in the listed rooms only. All other rooms keep the original value.",
                13,
                sea,
                True,
            )
            txt(
                36,
                145,
                f"Original control use   {perf['initial']['total_kwh']:.1f} kWh/year      |      Proposed use   {base['total_kwh']:.1f} kWh/year      |      Change   {result['change_kwh']:+.1f} kWh/year",
                11,
                ink,
            )
            xs = [40, 110, 211, 317, 423, 551, 689]
            row(
                177,
                xs,
                [
                    "Room",
                    "Before",
                    "After",
                    "Faster before",
                    "Faster after",
                    "Cooling unmet h",
                    "Check",
                ],
                True,
            )
            for j, (k, v) in enumerate(entries[offset : offset + 12]):
                row(
                    202 + 18 * j,
                    xs,
                    [
                        k,
                        *[
                            f"{v[n] * 100:.1f}%"
                            for n in (
                                "before",
                                "after",
                                "sensitivity_before",
                                "sensitivity_after",
                            )
                        ],
                        f"{v['unmet_before_h']:.2f} to {v['unmet_after_h']:.2f}",
                        "OK" if v["meets"] else "Review",
                    ],
                )
            txt(
                36,
                437,
                "Each percentage uses the same awake-hour denominator. The baseline and targeted cases were both simulated again from the reopened model.",
            )
            txt(
                36,
                458,
                "Room comments and sheet notes record proposed solar heat gain coefficients. Retain the higher design load for capacity screening.",
            )
            txt(
                36,
                480,
                "The physical glass, installation cost, daylight and realized shading remain subject to confirmation. This study holds visible transmission and U-value fixed.",
            )
            for i, n in enumerate(["idf", "sql"]):
                txt(
                    36,
                    508 + 18 * i,
                    "Initial " + n.upper() + "     " + perf["initial"][n + "_sha256"],
                    9,
                )
    if perf.get("services"):
        from bsa.split_system.notes import pages

        if "distribution" in perf:
            distribution.pages(perf["distribution"], page, row, txt, ink)
        pages(perf["services"], rows, b, page, row, txt, sea, ink, rust, c)
    if coordination:
        issues = coordination["issues"]
        for start in range(0, max(1, len(issues)), 9):
            page(
                "Room and installation review",
                f"{len(issues)} open topics   /   {len(coordination['grouped']['patterns'])} repeated patterns   /   Open Coordination.bcf to inspect the linked equipment.",
            )
            row(
                119,
                [42, 120, 206, 301, 396, 486, 594, 686],
                [
                    "Level",
                    "Areas",
                    "MEP items",
                    "Candidates",
                    "Overlaps",
                    "Raw cover",
                    "Adjusted",
                    "Boundary",
                ],
            )
            for i, lvl in enumerate(coordination["levels"][:6]):

                def pct(x):
                    return f"{x * 100:.2f}%" if x is not None else "Unknown"

                row(
                    137 + 16 * i,
                    [42, 120, 206, 301, 396, 486, 594, 686],
                    [
                        lvl["level"],
                        lvl["rooms"],
                        lvl["objects"],
                        lvl["candidate_pairs"],
                        lvl["intersections"],
                        pct(lvl["raw_enclosure_coverage"]),
                        pct(lvl["enclosure_coverage"]),
                        lvl["coverage_status"].replace("_", " "),
                    ],
                )
            txt(
                36,
                235,
                "Check closure against the source. Adjusted coverage tests a 0.1 mm edge tolerance only where the measured perimeter was incomplete.",
                9.5,
                quiet,
            )
            txt(
                36,
                254,
                "Reservation overlaps are possible conflicts with surveyed objects. Equipment and circular duct envelopes are conservative.",
                9.5,
                quiet,
            )
            row(
                283, [42, 136, 323, 565], ["Level", "Topic", "Elements", "Action"], True
            )
            for n, item in enumerate(issues[start : start + 9]):
                zone = item["evidence"].get("zone", "")
                action = dict(
                    outdoor_noise="Measure sound at the window",
                    drain_capacity="Check pump and branch limits",
                    window_head="Hold for lintel and fire review",
                    internal_opening="Confirm wall cut and access",
                    ventilation_opening="Check wall, fire seal and weatherproofing",
                    filter_reach="Check loaded filter throw",
                    coil_rating="Check coil flow and rating conditions",
                    indoor_height="Check unit height and space above ceiling",
                    winter_duty="Verify winter output at installed conditions",
                    operating_point="Measure terminal flow and noise",
                    reach="Check farthest occupied point",
                    speed_range="Verify alternate fan settings",
                    low_fan_reach="Check L fan flow and diffuser reach",
                    air_speed_sensitivity="Measure local air velocity",
                    ground_contact="Verify ground contact and comfort",
                    partition_mass="Check interior walls and comfort",
                    comfort="Review controls and weather",
                    floor_unclaimed="Confirm area classification",
                    zones_overlap="Check room partitions",
                    envelope_intersection="Coordinate service clearances",
                )[item["rule"]]
                ids = ", ".join(item["ids"][:5]) or "Survey"
                row(
                    306 + n * 23,
                    [42, 136, 323, 565],
                    [
                        item["level"],
                        item["rule"].replace("_", " "),
                        zone + "   " + ids,
                        action,
                    ],
                )
            if not issues:
                txt(
                    42,
                    314,
                    "No issues identified within these checks. Confirm all unmeasured areas and product data.",
                    10,
                    sea,
                )
            txt(
                36,
                531,
                "CHK marks an unmet or unverified design criterion. BCF identifies an additional coordination or sensitivity concern.",
                10,
                sea,
                True,
            )
    if "ifc_rooms" in m:
        if grouped:
            rooms = m["zones"]
        for start in range(0, len(rooms), 15):
            page(
                "IFC room and opening references",
                "Compare the source room names and GUIDs with the design keys on the plans and the reopened room numbers.",
            )
            xs = [40, 90, 214, 286, 390, 470, 548]
            row(125, xs, ["Zone", "Storey", "Room", "Use", "Area m2", "Windows", "IfcSpace GlobalId"], True)
            for i, z in enumerate(rooms[start:start + 15]):
                r = m["ifc_rooms"][z["id"]]
                row(150 + 21 * i, xs, [
                    z["key"], m["ifc_floors"][z["floor"]], r["number"], z["kind"],
                    f"{z['net_area_m2']:.2f}", len(r["windows"]), r["guid"],
                ])
            txt(36, 482, "Spaces use mid-height sections and body heights. Confirm changes in profile and structure above the ceiling.", 10, ink)
            from bsa.split_system.wall_cells import NOTE
            if m.get("thermal_openings") or any("connection_review" in r for r in m["ifc_rooms"].values()):
                txt(36, 505, "Counts follow IFC links. Check connection faces, virtual contacts and thermal opening allocations in the room evidence.")
            elif any("boundary_source" in r for r in m["ifc_rooms"].values()):
                txt(36, 505, NOTE, 10, rust)
            else:
                txt(36, 505, "Window counts match external IFC space boundaries. Confirm opening sizes, glass areas, local weather and north before use.")
            txt(36, 528, "Original IFC SHA-256    " + m["ifc_sha256"], 10, sea)
    if "ifc_scope" in m:
        from bsa.split_system.room_scope import pages as scope_pages
        scope_pages(m["ifc_scope"],page,row,txt,ink,rust)
    if perf.get("outlet_review"):
        from bsa.split_system.reach import pages as reach_pages
        reach_pages(perf["outlet_review"],page,row,txt,ink,rust)
    if "room_program" in b:
        from .program import pages as program_pages
        program_pages(base["zones"],b,page,row,txt,ink,rust)
    if "electricity_basis" in base:
        from .electricity import page_electricity

        page_electricity(perf, page, row, txt, ink, rust)
    if "operation" in base:
        from .operation import pages as operation_pages

        operation_pages(base, s, page, row, txt, ink, rust)
        if "comfort_hours" in base:
            from . import comfort_hours

            comfort_hours.pages(perf, page, row, txt, ink, rust)
    if "balanced_ventilation" in perf:
        from bsa.split_system import outdoor_sheets

        outdoor_sheets.pages(
            perf["services"]["balanced_ventilation"],
            perf["balanced_ventilation"],
            b["split"]["balanced_ventilation"],
            page,
            row,
            txt,
            ink,
            rust,
        )
    if "indoor_height" in perf:
        indoor_height.pages(perf["indoor_height"], page, row, txt, ink, rust)
    if "winter_duty" in perf:
        from bsa.split_system import winter

        winter.pages(perf["winter_duty"], page, row, txt, ink, rust)
    if "ground_review" in perf:
        from . import slab

        slab.pages(perf["ground_review"], page, row, txt, ink, rust)
    if "partition_review" in perf:
        from . import partition_report

        partition_report.pages(perf["partition_review"], page, row, txt, ink, rust)
    if "winter_weather" in perf:
        from bsa.split_system import winter_weather

        winter_weather.pages(perf["winter_weather"], page, row, txt, ink, rust)
    if "air_paths" in perf:
        from bsa.split_system import schematic

        schematic.pages(perf["air_paths"], page, row, txt, ink, rust)
    if "revision" in perf:
        from bsa.split_system.revision import pages
        pages(perf["revision"],page,row,txt,ink,rust)
    if "control_study" in perf:
        from .control_report import pages as control_pages
        control_pages(perf["control_study"],b,page,row,txt,ink,rust)
    if perf.get("drawing_sets"):
        from bsa.split_system.sheet_sets import register
        register(perf["drawing_sets"],page,row)
    if perf.get("installation_plans"):
        from bsa.split_system.detail import pages as detail_pages

        detail_pages(perf["installation_plans"],page,row,txt,ink)
    records = dict(hashes, Weather=perf["weather_sha256"])
    for key in ["reference", "base", "alternative"]:
        for f in ["idf", "sql"]:
            records[key + " " + f] = perf[key][f + "_sha256"]
    for start in range(0,len(records),25):
        page(
            "Model and calculation records",
            "SHA-256 of source inputs, operating point, reopened deliverables and simulation files. Native warning details accompany each result.",
        )
        part=list(records.items())[start:start+25]
        spacing = min(18, 309 / max(len(part) - 1, 1))
        for i, (k, v) in enumerate(part):
            txt(36, 122 + spacing * i, k, 10, sea, True)
            txt(190, 122 + spacing * i, v, 10, ink)
    for i, line in enumerate(
        [
            m["credit"],
            m["source"],
            b["references"]["units"],
            b["references"]["supply"],
            b["references"]["weather"],
        ]
    ):
        txt(36, 447 + 20 * i, line, 9)
    c.save()
    return number
