"""Report only the measured installation and separate it from model and field conditions."""

from . import facade, transit, window_heads
from .performance import DATA
from .terminals import PANELS, assembly
from reportlab.lib.colors import HexColor


def pages(service, rows, b, page, row, txt, sea, ink, rust, c):
    served = service["rooms"]
    tag = "Circuit" if "parallel_service" in b["split"] else "Room"
    if all("sleeve" in served[t["key"]] for t in rows):
        for first in range(0, len(rows), 12):
            page(
                facade.TITLE,
                "Surveyed wall paths along the pipe axis across the full 430 mm opening. Elevations use reopened pipe ends and the design tolerance.",
            )
            cols = [41, 101, 230, 315, 412, 504, 597, 691]
            row(
                119,
                cols,
                [
                    tag,
                    "Host references",
                    "Levels",
                    "Low m",
                    "High m",
                    "Min mm",
                    "Max mm",
                    "Rack m",
                ],
                True,
            )
            for i, t in enumerate(rows[first : first + 12]):
                key = t["key"]
                row(145 + 22 * i, cols, facade.fields(key, served[key]))
            txt(37, 438, "Coordination limits", 13, rust, True)
            for i, line in enumerate(
                [
                    "Levels gives the survey storey count for outdoor and drain access checks. Rack gives the setback from the inner face.",
                    "Wall paths follow the service angle. The longest path is marked on the service plan. Allow separately for end projections and seals.",
                    "Source footprints are extruded over their recorded heights. Confirm beams, slabs, overhangs and hidden services on site.",
                    "Obtain structural, fire and weatherproofing approvals before drilling. Check platform support and discharge conditions separately.",
                ]
            ):
                txt(37, 465 + i * 17, line, 10, ink)
    internal = list(transit.rows(served))
    for first in range(0, len(internal), 12):
        page(
            transit.TITLE,
            "Pipe routes across a neighbouring room. Opening centres in survey coordinates. Confirm rights of access, fire protection and structure.",
        )
        cols = [41, 105, 171, 269, 354, 439, 520, 597, 675, 739]
        row(
            119,
            cols,
            [
                tag,
                "Via",
                "IFC host",
                "X m",
                "Y m",
                "Z m",
                "W mm",
                "H mm",
                "Wall mm",
                "Basis",
            ],
            True,
        )
        for i, values in enumerate(internal[first : first + 12]):
            row(145 + 22 * i, cols, values)
        txt(37, 438, "Verify before installation", 13, rust, True)
        txt(37, 465, "Dimensions refer to the reopened reference wall. Inspect supports, insulation, drainage, fire stops and concealed services on site.", 10, ink)
        txt(37, 482, "The internal opening is a proposal. Check the source IFC wall and obtain approval before any work.", 10, ink)
    windows = list(window_heads.rows(served))
    for first in range(0, len(windows), 12):
        page(
            window_heads.TITLE,
            "Proposed sleeves above surveyed IFC openings. Check the lintel, reinforcement, supports, waterproofing and fire stopping before drilling.",
        )
        cols = [41, 109, 204, 302, 402, 500, 606, 728]
        row(
            119,
            cols,
            [
                tag,
                "Opening",
                "Head m",
                "Sill of cut m",
                "Gap mm",
                "Min mm",
                "Basis",
                "Review",
            ],
            True,
        )
        for i, values in enumerate(windows[first : first + 12]):
            row(145 + 22 * i, cols, values)
        txt(37, 438, "Hold for structural and installation review", 13, rust, True)
        for i, line in enumerate(
            [
                "Gap is measured to the lower sleeve limit using the reopened pipe end, design drain fall and set-out allowance.",
                "Minimum gaps are project inputs. See services.json for the source, window, opening and host wall identifiers.",
                "Check sash travel, discharge recirculation, access, hidden services and site dimensions. The opening is a proposal only.",
            ]
        ):
            txt(37, 465 + i * 17, line, 10, ink)
    names = sorted({t.get("terminal") for t in rows} & PANELS.keys())
    if names:
        for first in range(0, len(rows), 10):
            page(
                "Supply diffuser selection",
                "Titus ceiling diffusers at the design flow. Total pressure in Pa, terminal velocities in ft/min, throw in m. NC is a catalogue bound.",
            )
            cols = [41, 150, 226, 301, 384, 464, 543, 627, 702]
            row(
                120,
                cols,
                [
                    "Outlet",
                    tag,
                    "Inlet mm",
                    "L/s",
                    "TP Pa",
                    "T150",
                    "T100",
                    "T50",
                    "NC max",
                ],
                True,
            )
            for i, t in enumerate(rows[first : first + 10]):
                q = served[t["key"]]["air"]
                row(
                    145 + 17 * i,
                    cols,
                    [
                        "S" + t["key"][1:] + " " + q.get("terminal", "TMRA"),
                        t["key"],
                        f"{t['diameter_mm']:g}",
                        f"{t['q_lps']:g}",
                        f"{t['terminal_pa']:.2f}",
                        *[f"{q[a]:.2f}" for a in ("t150_m", "t100_m", "t50_m")],
                        q["terminal_nc_upper"],
                    ],
                )
            txt(
                37,
                335,
                "Check the ceiling and turning plenum before ordering",
                13,
                rust,
                True,
            )
            for i, line in enumerate(
                [
                    "Titus type 3 lay-in assemblies with proposed side inlets. See the next schedule for neck sizes and ceiling drops.",
                    "Verify the assumed turn and transition losses, insulation, ceiling, supports, access and air delivery on site.",
                    "At-ceiling isothermal throws. Confirm cooling throw and occupied speed at the installed operating point.",
                    "NC uses 10 dB absorption and the next tabulated upper bound. Unit sound pressure and NC are separate checks.",
                    "The face and neck are modelled as clearance envelopes. Obtain an approved fabrication detail for the complete plenum.",
                ]
            ):
                txt(37, 363 + i * 23, line, 10, ink)
        page(
            "Ceiling assembly and source schedule",
            "Dimensions in mm. Ceiling drop is from the soffit. Projection is below the ceiling. The plate gap excludes insulation and supports.",
        )
        xs = [41, 143, 229, 318, 416, 512, 610, 702]
        row(
            118,
            xs,
            [
                "Model",
                "Module",
                "Inlet",
                "Neck",
                "Neck OD",
                "Drop",
                "Projection",
                "Plate gap",
            ],
            True,
        )
        refs = {}
        for i, name in enumerate(names):
            product = PANELS[name]
            refs[product["drawing"]] = product
            mm = next(t["diameter_mm"] for t in rows if t.get("terminal") == name)
            v = assembly(mm, name=name)
            sizes = (
                v["module_mm"],
                mm,
                v.get("nominal_neck_mm", mm),
                v["neck_mm"],
                440 + v.get("extension_mm", 0),
                v["projection_mm"],
                v["plate_gap_mm"],
            )
            row(144 + 20 * i, xs, [name, *[f"{x:g}" for x in sizes]])
        for i, product in enumerate(refs.values()):
            y = 232 + 152 * i
            txt(37, y, "Titus    /    " + product["submittal"], 12, rust, True)
            for j, label in enumerate(("performance", "drawing")):
                txt(
                    37,
                    y + 22 + j * 46,
                    label.capitalize() + "    /    " + product[label],
                    10,
                    ink,
                )
                txt(
                    37,
                    y + 42 + j * 46,
                    "SHA256    " + product[label + "_sha256"],
                    10,
                    sea,
                )
    batch = 6 if b["split"].get("setout_tolerance_m") else 9
    for start in range(0, len(rows), batch):
        chunk = rows[start : start + batch]
        page(
            "Outdoor equipment and routes",
            "Editable service runs from reopened connectors. Local coordinates and line lengths in m. Cooling charge and condensate values are design checks.",
        )
        cols = [41, 92, 183, 265, 344, 419, 493, 562, 635, 709]
        row(
            119,
            cols,
            [
                "ID",
                "Outdoor",
                "East",
                "North",
                "Centre",
                "Mass kg",
                "L OD mm",
                "G OD mm",
                "Each line m",
                "R32 kg",
            ],
            True,
        )
        for i, t in enumerate(chunk):
            k = t["key"]
            v = served[k]
            dev = DATA["devices"][t["indoor"]]
            u = v["refrigerant"]
            row(
                143 + 15 * i,
                cols,
                [
                    k,
                    v["outdoor"],
                    *[f"{p:+.3f}" for p in v["outdoor_xyz"]],
                    v["mass_kg"],
                    dev["liquid_mm"],
                    dev["gas_mm"],
                    f"{u['liquid_m']:.3f}",
                    f"{u['charge_kg']:.2f}",
                ],
            )
        txt(
            36,
            287,
            "Condensate     /     DN20     /     26 mm OD     /     proposed downstream air break",
            13,
            sea,
            True,
        )
        row(
            315,
            cols,
            [
                "ID",
                "Plan m",
                "Fall mm",
                "Slope",
                "Spans",
                "Peak L/h",
                "Test L/h",
                "Limit L/h",
                "Lift m",
                "Extra kg",
            ],
            True,
        )
        for i, t in enumerate(chunk):
            k = t["key"]
            q = served[k]["condensate"]
            u = served[k]["refrigerant"]
            row(
                339 + 15 * i,
                cols,
                [
                    k,
                    f"{q['plan_m']:.3f}",
                    f"{q['fall_mm']:.1f}",
                    f"{100 * q['slope']:.1f}%",
                    q["spans"],
                    f"{q['peak_lph']:.2f}",
                    f"{q['check_lph']:.1f}",
                    f"{q['capacity_lph']:.1f}",
                    f"{u['lift_m']:+.2f}",
                    f"{u['extra_kg']:.2f}",
                ],
            )
        for i, line in enumerate(
            [
                "Straight copper pairs. Check service loops, refrigerant concentration and room volume before release. Lift is a signed equipment-centre offset.",
                f"Peak from latent duty. Half-full Manning capacity with assumed bore {b['split']['drain_bore_mm']} mm and n = {b['split']['manning_n']}. Confirm pump discharge, supports, insulation and trap requirements.",
                "Maintain at least 1% fall to the proposed air break. Survey downstream route. Confirm defrost collection separately from the indoor condensate.",
                "Confirm external access, structural support, manufacturer connection offsets, opening approval and weather sealing.",
            ]
        ):
            txt(37, 482 + 16 * i, line, 10, ink)
        page(
            "Delivered airflow and control",
            "Daikin H fan curves intersect the supply and return pressure loss. Additional resistance is held fixed for the filter test. Flow in L/s and pressure in Pa.",
        )
        cols = [41, 99, 186, 268, 347, 433, 518, 602, 682, 745]
        row(
            119,
            cols,
            [
                "ID",
                "Target",
                "Fan",
                "Path",
                "Trim",
                "Open",
                "Balanced",
                "Filter",
                "Lp dBA",
                "NC max",
            ],
            True,
        )
        for i, t in enumerate(chunk):
            k = t["key"]
            q = served[k]["air"]
            row(
                143 + 16 * i,
                cols,
                [
                    k,
                    *[
                        f"{q[a]:.2f}" if q[a] is not None else "Outside"
                        for a in [
                            "target_lps",
                            "fan_pa",
                            "path_pa",
                            "trim_pa",
                            "unbalanced_lps",
                            "balanced_lps",
                            "dirty_lps",
                        ]
                    ],
                    q["indoor_catalogue_dba"],
                    q["terminal_nc_upper"],
                ],
            )
        txt(
            36,
            293,
            "Ceiling jet reach     /     horizontal isothermal test",
            13,
            sea,
            True,
        )
        cols = [41, 99, 192, 282, 372, 468, 566, 670]
        row(
            320,
            cols,
            [
                "ID",
                "T150 m",
                "T100 m",
                "T50 m",
                "T50 filter m",
                "Coverage",
                "With filter",
                "Filter / target",
            ],
            True,
        )
        for i, t in enumerate(chunk):
            k = t["key"]
            q = served[k]["air"]
            row(
                343 + 15 * i,
                cols,
                [
                    k,
                    *[
                        f"{q[a]:.2f}"
                        for a in ["t150_m", "t100_m", "t50_m", "dirty_t50_m"]
                    ],
                    *[
                        f"{100 * x:.1f}%"
                        for x in (
                            t["coverage"],
                            q["dirty_coverage"],
                            q["dirty_lps"] / q["target_lps"],
                        )
                    ],
                ],
            )
        for i, line in enumerate(
            [
                f"Open excludes balancing trim. Outside means no bounded root. Filter adds {b['split']['filter_allowance_pa']} Pa at design flow. Verify the H setting and actual plenum resistance.",
                "EnergyPlus uses the balanced design flow and fan pressure including trim. Indoor catalogue pressure level and diffuser NC are distinct quantities.",
                "T150, T100 and T50 use terminal speeds of 150, 100 and 50 ft/min. Reach is clipped to the visible plan. Cooling drop and occupied velocity need measurement.",
                "Commissioning pending. Record supply and return flow, pressure, occupied-zone velocity, temperature and acoustic readings against the saved IDs.",
            ]
        ):
            txt(37, 483 + 16 * i, line, 10, ink)
        if b["split"].get("setout_tolerance_m"):
            tol = 1000 * b["split"]["setout_tolerance_m"]
            page(
                "Installation sensitivity",
                "Check nominal placement and both indoor set-out displacements. Outdoor rack and surveyed windows held fixed.",
            )
            cols = [41, 100, 197, 282, 365, 448, 536, 624, 710]
            row(
                121,
                cols,
                [
                    "ID",
                    "Rack m",
                    "Shift mm",
                    "Clean",
                    "Loaded",
                    "Far m",
                    "T50 / far",
                    "Low tap" if b["split"].get("low_tap_reach") else "ODU",
                    "Review",
                ],
                True,
            )
            for i, t in enumerate(chunk):
                data = served[t["key"]]
                for j, w in enumerate(data["stress"]["trials"]):
                    row(
                        146 + i * 55 + j * 15,
                        cols,
                        [
                            t["key"] if j == 0 else "",
                            f"{data['setback_m']:.3f}" if not j else "",
                            f"{w['offset_m'] * 1000:+.0f}",
                            f"{100 * w['clean']:.2f}%",
                            f"{100 * w['loaded']:.2f}%",
                            f"{w['far_m']:.3f}",
                            f"{w['ratio']:.3f}",
                            f"{100 * w['low']:.2f}%"
                            if "low" in w
                            else data["outdoor"]
                            if j == 0
                            else "",
                            ("OK" if data["stress"]["passed"] else "CHECK")
                            if j == 0
                            else "",
                        ],
                    )
            for j, line in enumerate(
                [
                    f"Rack setback from inside face along the service axis. Increase indoor depth by {tol:g} mm for positive shift. Check access, sleeves, drain fall and reach.",
                    "Shown shifts are discrete project checks. Confirm intermediate construction positions, structural support and actual wall thickness.",
                    "Low tap uses the shortest of the rated throws and both L network throws. OK checks design flow. Confirm reduced-speed delivery separately."
                    if b["split"].get("low_fan_network")
                    else "Low tap is a reach sensitivity at the shortest catalogue throw. OK checks design flow. Confirm reduced-speed fan delivery separately."
                    if b["split"].get("low_tap_reach")
                    else "The lowest clean and loaded reach fractions and longest throw path inform selection. The circuit dimensions and annual model use the nominal setting.",
                    "Reach compares distances to one micrometre for reproducibility. This rounding does not specify installation accuracy.",
                ]
            ):
                txt(37, 469 + j * 18, line, 10, ink)
    for floor, v in service["noise"].items():
        whole = v.get("whole_window")
        source = (
            f"{v['source_count']} units on {len(v['source_levels'])} floors together"
            if "source_levels" in v
            else f"Source floor {floor}"
        )
        page(
            "Facade noise from condensers alone"
            if "balanced_ventilation" in b["split"]
            else "Cooling noise at the facade",
            f"{source}   /   Top ten of {len(v['receivers'])} "
            + ("window bounds" if whole else "window centres")
            + "   /   "
            + (
                "All surveyed storeys"
                if b["split"].get("all_storeys")
                else "Source storey only"
            )
            + "   /   See services.json for individual contributions.",
        )
        critical = v["critical"]
        txt(36, 131, "Critical window     " + critical, 14, ink, True)
        txt(
            395,
            131,
            f"{v['worst_dba']:.1f} dBA     /     {v['margin_db']:+.1f} dB margin",
            16,
            sea if v["status"] == "pass" else rust,
            True,
        )
        row(
            169,
            [41, 167, 301, 416, 535, 681],
            [
                "Window / floor" if b["split"].get("all_storeys") else "Receiver",
                "Nearest m",
                "Loudest unit",
                "Unit dBA",
                "Upper bound" if whole else "Combined level",
                "dBA",
            ],
            True,
        )
        for i, w in enumerate(sorted(v["receivers"], key=lambda x: -x["sum_dba"])[:10]):
            at = 196 + 23 * i
            loud = max(w["sources_dba"], key=w["sources_dba"].get)
            row(
                at,
                [41, 167, 301, 416, 535, 681],
                [
                    w["id"] + (" / " + w["level"] if "level" in w else ""),
                    f"{w['nearest_m']:.2f}",
                    loud,
                    f"{w['sources_dba'][loud]:.2f}",
                    "",
                    f"{w['sum_dba']:.2f}",
                ],
            )
            c.setFillColor(HexColor("#e6eff0"))
            c.rect(535, 595 - at, 121, 7, fill=1, stroke=0)
            c.setFillColor(HexColor(sea))
            c.rect(
                535,
                595 - at,
                min(121, max(0, 121 * w["sum_dba"] / 65)),
                7,
                fill=1,
                stroke=0,
            )
        for i, line in enumerate(
            [
                f"Window target {b['split']['window_dba']} dBA. Assumed directivity {b['split']['directivity']}. Doubling directivity gives {v['doubled_directivity_dba']:.1f} dBA at the critical window. Bars span 0 to 65 dBA.",
                "Each unit uses its own closest point on the window volume. Adding these energies gives an upper bound. No barrier credit."
                if whole
                else "Sum independent source energies after point-source spreading. No barrier credit. Check near-field geometry, neighbouring levels, reflections, vibration and tones.",
                *(
                    [
                        f"Peak at centres {v['centre_peak_dba']:.2f} dBA. Peak at common sample points {v['sample_peak_dba']:.2f} dBA. Each sample is closest to the loudest contributor."
                    ]
                    if whole
                    else []
                ),
                "Measurements and local limits remain outstanding. Nominal outdoor sound power does not establish indoor sound pressure.",
                "Reference data     Daikin 3D081327C, 3D085960C, 3D081329C. Site guides 4P519439-12W, 3P645642-1A and 4P550955-1D.",
                "Broadband calculations adapted from Acoustic Toolbox and Pawan Gu. See catalogue.json for the source documents and the module for licence notices.",
            ]
        ):
            txt(37, 451 + 17 * i, line, 10, ink)
    if "wind" in service:
        from .low_speed import pages as low_pages
        from .wind import pages as wind_pages

        low_pages(served, b, page, row, txt, ink, rust)
        wind_pages(service["wind"], page, row, txt, ink, rust)
