"""Coordination report for a reopened service graph and its design calculations."""

from collections import Counter
import math

from pypdf import PdfReader
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

from . import air_tables, ceiling_reserve, routed_piping


NAVY = "#123647"
TEAL = "#006E69"
INK = "#304D5A"
ALERT = "#98401C"
MUTED = "#53707A"


def passage_rows(book, plan, study):
    """Trace each pipe by the room it leaves and by wall station."""
    from hashlib import sha256

    crossings = []
    for key, group in study["brief"]["plant"].items():
        row = study["issued"][key]["plant"]
        if "via" not in row:
            continue
        unit = row["unit"]
        basis = sha256(group["transit"]["source"].encode("utf-8")).hexdigest()[:12]
        lines = plan["services"]["pipes"]
        for tag, pipe in sorted(lines.items()):
            if pipe["a"] != unit:
                continue
            cuts = [
                c
                for level in plan["levels"]
                for c in level["air_openings"]
                if c["duct"] == tag
            ]
            for cut in sorted(
                cuts, key=lambda c: math.dist(pipe["start"], c["centre_m"])
            ):
                crossings.append(
                    [
                        unit,
                        tag,
                        plan["room_numbers"][cut["room"]],
                        cut["wall"],
                        plan["room_numbers"][cut["next_room"]]
                        if "next_room" in cut
                        else "Outdoors",
                        f"{cut['opening_m'] * 1000:.1f}",
                        f"{round(cut['centre_m'][2], 9):+.4f}",
                        basis,
                    ]
                )
    if crossings:
        book.rows(
            "Proposed service passages",
            "Basis identifies the transit note in the brief by SHA256. Confirm permission, structure, fire stopping, acoustic seals and access before drilling.",
            [42, 118, 206, 298, 368, 468, 578, 688],
            ["Unit", "Pipe", "From", "Wall", "To", "Square mm", "Centre m", "Basis"],
            crossings,
        )
    moves = []
    for trial in study.get("passage_trials", []):
        if "after_xyz" not in trial:
            continue
        attempt = trial["attempts"][-1]
        moves.append(
            [
                plan["room_numbers"][trial["room"]],
                plan["room_numbers"][attempt["neighbour"]],
                trial["unit"],
                str(len(trial["attempts"])),
                *[
                    f"{p[0]:.3f} / {p[1]:.3f}"
                    for p in (trial["before_xyz"], trial["after_xyz"])
                ],
                f"{1000 * math.dist(trial['before_xyz'], trial['after_xyz']):.1f}",
            ]
        )
    if moves:
        book.rows(
            "Initial cabinet relocation",
            "Original design search in survey coordinates. Earlier attempts did not fit. Refer to the current plan for the issued layout.",
            [42, 130, 234, 300, 380, 524, 682],
            [
                "Served",
                "Transit",
                "Unit",
                "Trials",
                "First X / Y m",
                "Fitted X / Y m",
                "Move mm",
            ],
            moves,
        )


class Book:
    def __init__(self, path, plan):
        self.path = path
        self.c = Canvas(str(path), pagesize=(842, 595), invariant=True)
        self.c.setTitle("Air system performance review")
        self.c.setAuthor("Building Services BIM Agent")
        self.identity = (
            "IFC   "
            + plan["ifc_sha256"][:16]
            + "      /      DESIGN   "
            + plan["design_sha256"][:16]
        )
        self.printed = []
        self.bottom = 595

    def text(self, x, y, s, size=10, bold=False, color=INK, space=None):
        value = str(s)
        if not value or not value.isascii() or not value.isprintable():
            raise ValueError("Unsupported report field")
        font = "Helvetica-Bold" if bold else "Helvetica"
        width = self.c.stringWidth(value, font, size)
        limit = 806 - x if space is None else space
        if width > limit:
            size *= limit / width
        if size < 7:
            raise ValueError("Performance report field too long " + value[:28])
        self.c.setFillColor(HexColor(color))
        self.c.setFont(font, size)
        self.c.drawString(x, 595 - y, value)
        self.printed[-1].append(" ".join(value.split()))

    def band(self, x, y, w, h, color):
        self.c.setFillColor(HexColor(color))
        self.c.rect(x, 595 - y - h, w, h, stroke=0, fill=1)

    def page(self, title, subtitle):
        if self.printed:
            self.c.showPage()
        self.printed.append([])
        self.band(36, 27, 16, 4, TEAL)
        self.text(63, 33, "MECHANICAL     /     AIR SYSTEMS", 9, True, TEAL)
        self.text(688, 33, "DESIGN REVIEW", 10, True, ALERT)
        self.text(36, 74, title, 25, True, NAVY)
        self.text(36, 96, subtitle, 10, False, MUTED)
        self.band(36, 548, 770, 1, "#C4D6D9")
        self.text(36, 569, self.identity, 8, True, MUTED)
        self.text(552, 569, "PROPOSED    /    CHECK BEFORE USE", 8, True, ALERT)
        self.text(781, 569, f"{len(self.printed):02d}", 10, True, NAVY)

    def grid(self, y, left, heads, rows, pitch=22):
        for i, line in enumerate([heads, *rows]):
            yy = y + i * pitch
            if not i or not i % 2:
                self.band(36, yy, 770, pitch, "#DDEDEB" if not i else "#F2F6F7")
            for x, end, s in zip(left, [*left[1:], 808], line, strict=True):
                self.text(
                    x,
                    yy + pitch * 0.68,
                    s,
                    9.1,
                    not i or x == left[0],
                    NAVY if not i else INK,
                    end - x - 6,
                )

    def rows(self, title, note, cols, heads, rows):
        for start in range(0, len(rows), 17):
            block = rows[start : start + 17]
            height = (1 + len(block)) * 21
            if start or self.bottom + 56 + height > 532:
                self.page(title, note)
                top = 120
            else:
                self.text(36, self.bottom + 24, title, 15, True, NAVY)
                self.text(36, self.bottom + 42, note, 9.5, False, MUTED)
                top = self.bottom + 56
            self.grid(top, cols, heads, block, 21)
            self.bottom = top + height

    def finish(self):
        self.c.save()
        pages = PdfReader(self.path).pages
        for page, lines in zip(pages, self.printed, strict=True):
            read = Counter(
                " ".join(s.split()) for s in page.extract_text().splitlines()
            )
            missing = Counter(lines) - read
            if missing:
                raise ValueError(
                    "Performance report readback " + str(list(missing)[:3])
                )
        return len(self.printed)


def filter_rows(book, plan):
    rows, checks = [], []
    limits = []
    for tag, trial in plan["filter_response"].items():
        steady = trial.get("unchanged_speed")
        reset = trial["reset"]
        group = plan["fans"][tag]
        if "minimum_retained_fraction" in group:
            end = min(sorted(trial["retained"]), key=trial["retained"].get)
            fraction = trial["retained"][end]
            required = group["minimum_retained_fraction"]
            limits.append(
                [
                    tag,
                    group["unit"],
                    group["selected"],
                    end,
                    f"{required:.3%}",
                    f"{fraction:.3%}",
                    f"{100 * (fraction - required):+.3f}",
                ]
            )
        if not steady:
            status = trial["reason"]
        elif trial["input_over_limit"]:
            status = "Input limit exceeded"
        elif trial["status"] == "no_increment":
            status = "No increment"
        else:
            status = "Solved"
        checks.append(
            [
                tag,
                trial["boundary"].replace("_", " "),
                f"{trial['clean']['speed_ratio']:.1%}",
                f"{reset['speed_ratio']:.1%}",
                f"{steady['fan_pa']:.2f}" if steady else "-",
                f"{steady['electric_w']:.2f}" if steady else "-",
                status,
            ]
        )
        for mark, target in reset["terminal_m3h"].items():
            node = plan["nodes"][mark]
            rows.append(
                [
                    tag,
                    mark,
                    node.get("loss_curve", {}).get("basis", "quadratic"),
                    f"{target:.1f}",
                    f"{steady['terminal_m3h'][mark]:.1f}" if steady else "pending",
                    f"{trial['retained'][mark]:.2%}" if steady else "-",
                    f"{target:.1f}",
                ]
            )
    book.rows(
        "Filter loading at unchanged speed",
        "Independent fan tests at fixed boundaries. Pressure and input apply before speed reset. Confirm common plenum pressure on site.",
        [43, 137, 240, 315, 384, 444, 505],
        ["Fan", "Boundary", "Clean", "Reset", "Pa", "Input W", "Check"],
        checks,
    )
    if limits:
        book.rows(
            "Minimum terminal delivery under filter loading",
            "Lowest predicted fraction before a speed reset. Margin in percentage points. Small margins require additional testing and control verification.",
            [43, 129, 211, 397, 498, 591, 694],
            ["Fan", "Unit", "Option", "End", "Required", "Predicted", "Margin"],
            limits,
        )
    book.rows(
        "Predicted branch response",
        "Volumes in m3/h. Quadratic allowances, fixed balancing and filter resistance. Verify reset and simultaneous delivery by measurement.",
        [43, 177, 319, 418, 508, 619, 720],
        ["Fan", "End", "Loss basis", "Clean", "No reset", "Retained", "Reset"],
        rows,
    )


def reselection_rows(book, plan, comparison):
    duties = []
    reasons = []
    pipes = []
    drives = []
    for key, row in sorted(comparison["room_changes"].items()):
        number = plan["room_numbers"][key]
        short = row["previous_shortfall"]
        reasons.append(
            [
                number,
                row["unit"],
                f"{short['sensible_w']:.1f}",
                f"{short['unit_m3h']:.1f}",
                f"{short['ends_m3h']:.1f}",
            ]
        )
        for label, stage in [("Prior", "before"), ("Issued", "after")]:
            v = row[stage]
            if fan := v.get("fan"):
                drives.append(
                    [
                        number,
                        label,
                        fan["mark"],
                        fan["selected"],
                        f"{fan['clean_pa']:.2f}",
                        f"{fan['loaded_pa']:.2f}",
                        f"{fan['loaded_w']:.2f}",
                        f"{fan['retained_fraction']:.3%}",
                    ]
                )
            duties.append(
                [
                    number,
                    label,
                    row["unit"],
                    v["selection"],
                    f"{v['load_w']:.1f}",
                    f"{v['sensible_w']:.1f}",
                    str(v["pairs"]),
                    f"{v['scheduled_m3h']:.1f}",
                ]
            )
            pipes.append(
                [
                    number,
                    label,
                    row["unit"],
                    str(len(v["ducts"])),
                    f"{v['straight_m']:.3f}",
                    str(v["joints"]),
                    f"{v['worst_pa']:.2f}",
                ]
            )
    book.rows(
        "Capacity check against the revised load",
        "Shortfalls on the prior selection. Thermal duty includes reserve. Air limits use the required room flow before rounding.",
        [42, 169, 298, 457, 607],
        ["Room", "Unit", "Capacity gap W", "Unit gap m3/h", "Terminal gap m3/h"],
        reasons,
    )
    if drives:
        book.rows(
            "Recirculation fan change",
            "Sum of inlet and outlet path losses. Loaded head and electrical input use reset speed. Retained flow is the lowest fraction before reset.",
            [43, 111, 188, 254, 428, 519, 617, 708],
            [
                "Room",
                "Stage",
                "Fan",
                "Option",
                "Clean Pa",
                "Loaded Pa",
                "Loaded W",
                "Retained",
            ],
            drives,
        )
    book.rows(
        "Equipment and air distribution",
        f"{comparison['unchanged_terminals']} terminals outside the released rooms checked. Each pair has one supply and one return.",
        [42, 114, 178, 243, 461, 541, 617, 690],
        [
            "Room",
            "Stage",
            "Unit",
            "Selection",
            "Load W",
            "Unit W",
            "Pairs",
            "Flow m3/h",
        ],
        duties,
    )
    book.rows(
        "Impact on the routed network",
        "Straight lengths from both reopened issues. Pressure is the larger calculated inlet or outlet path loss at design duty.",
        [42, 142, 240, 334, 445, 566, 668],
        ["Room", "Stage", "Unit", "Runs", "Duct m", "Joints", "Worst Pa"],
        pipes,
    )

    retained = []
    for key in sorted(comparison["room_changes"]):
        room = plan["room_layout"]["rooms"][key]
        if "retention" not in room:
            continue
        audit = room["retention"]
        row = next(c for c in room["options"] if c["candidate"] == room["selected"])
        for mark in sorted(v.removeprefix("Held-") for v in audit["fixed"]):
            retained.append(
                [
                    plan["room_numbers"][key],
                    room["initial"]["unit"],
                    "Tee to outlets" if row.get("cross_feed") else "Local tree",
                    f"{1000 * math.dist(audit['before_xyz'], audit['after_xyz']):.1f}",
                    mark,
                ]
            )
    if retained:
        book.rows(
            "Retained services in revised rooms",
            "Movement is measured between cabinet centres. Review access, installation space and the selected connection faces.",
            [42, 125, 208, 343, 466],
            ["Room", "Unit", "Branch", "Move mm", "Protected service"],
            retained,
        )


def ventilation_tables(book, plan, study):
    from . import routed_intake

    duties, paths, ratings = [], [], []
    for key, r in study["issued"].items():
        if "ventilation" not in r:
            continue
        item = r["ventilation"]
        equipment = routed_intake.selected(study["brief"], r, plan.get("controls", {}))
        number = plan["room_numbers"][key]
        a, b = [item[k] for k in ("intake", "extract")]
        duties.append(
            [
                number,
                a["unit"],
                b["unit"],
                f"{item['required_lps']:.2f}",
                f"{a['q_m3h']:.1f}",
                f"{b['q_m3h']:.1f}",
                f"{item['hood_clear_m']:.3f}",
                f"{item['terminal_separation_m']:.3f}",
            ]
        )
        ratings.append(
            [
                number,
                a["unit"],
                f"{item['supply_fan_w']:.2f}",
                *[
                    f"{item['required'][k]:.1f} / {equipment[k]:.1f}"
                    for k in routed_intake.CAPS
                ],
            ]
        )
        for side in (a, b):
            setback = side["opening_clear_m"]
            paths.append(
                [
                    number,
                    side["unit"],
                    side["fan"],
                    side["hood"],
                    side["wall"],
                    side["terminal"],
                    f"{side['loaded_w']:.2f}",
                    f"{side['access']['depth_m']:.3f}",
                    "Check" if setback is None else f"{setback:.3f}",
                ]
            )
    book.rows(
        "Balanced outdoor air    /    Proposed paths",
        "Dedicated paths in the listed rooms only. Plan distances between hood edges and terminal centres. Check plume return, treatment and field delivery.",
        [42, 113, 190, 268, 361, 466, 573, 674],
        [
            "Room",
            "Intake",
            "Extract",
            "Need L/s",
            "Supply m3/h",
            "Extract m3/h",
            "Hood gap m",
            "Terminal gap m",
        ],
        duties,
    )
    book.rows(
        "Outdoor air equipment and access",
        "Loaded filter input at design flow. Projected separation from modelled openings on the storey. Check all levels and other contaminants on site.",
        [42, 117, 183, 253, 337, 419, 515, 595, 679],
        [
            "Room",
            "Unit",
            "Fan",
            "Hood",
            "Wall",
            "Terminal",
            "Input W",
            "Bay m",
            "Opening m",
        ],
        paths,
    )
    book.rows(
        "Neutral outdoor supply    /    Capacity check",
        "Scheduled flow with fan heat added to cooling only. Required with reserve / selected rating in W. Confirm with manufacturer.",
        [42, 115, 191, 276, 398, 515, 649],
        ["Room", "Unit", "Fan W", "Sensible", "Latent", "Total cooling", "Heating"],
        ratings,
    )
    rows = []
    for key in study["brief"]["ventilation"]["rooms"]:
        data = study["issued"][key]["ventilation"]
        unit = data["intake"]
        pair = unit.get("plant")
        rows.append(
            [
                plan["room_numbers"][key],
                unit["unit"],
                pair["targets"]["dx"] if pair else "Missing",
                unit.get("drain", {}).get("target", "Missing"),
                unit["wall"],
                *[
                    f"{data['required'][field]:.1f} / "
                    + (f"{pair['ratings'][field]:.1f}" if pair else "Check")
                    for field in ("cooling_w", "heating_w")
                ],
            ]
        )
    book.rows(
        "Intake plant pairing",
        "Required with reserve / stated net capacity in W at permitted lengths. Confirm ratings and charge. Missing connections need design.",
        [42, 124, 204, 301, 394, 480, 646],
        ["Room", "Intake", "Outdoor", "Air break", "Wall", "Total cooling", "Heating"],
        rows,
    )


def thermal_tables(book, plan, study):
    sampling = []
    ratings = []
    fresh = []
    contacts = []
    spec = study["brief"]
    products = {u["selection"]: u for u in spec["units"]}
    for key, issue in study["issued"].items():
        room = plan["room_numbers"][key]
        result = study["rooms"][key]["thermal"]
        shell = result["envelope"]
        low, high = (result["cases"][name] for name in ("declared", "outdoors"))
        sampling.append(
            [
                room,
                str(result["people"]),
                str(len(shell["unresolved_walls"])),
                str(len(shell["unassigned_openings"])),
                f"{low['facade_m']:.3f}",
                f"{high['facade_m']:.3f}",
                f"{low['glass_m2']:.3f}",
                f"{high['glass_m2']:.3f}",
                f"{low['sensible_w']:.1f}",
                f"{high['sensible_w']:.1f}",
            ]
        )
        for face in shell["faces"]:
            if face["role"] == "unresolved":
                state = {True: "External", False: "Internal", None: "Missing"}[
                    face["declared_external"]
                ]
                contacts.append(
                    [
                        room,
                        face["mark"],
                        face["wall"],
                        f"{face['contact_m']:.3f}",
                        state,
                        face["opposite"],
                        "Both" if face["declared_external"] else "B only",
                    ]
                )
        limits = products[issue["selection"]]
        required = result["required"]
        ratings.append(
            [
                room,
                issue["unit"],
                *[
                    f"{required[k]:.1f} / {limits[k]:.1f}"
                    for k in ("sensible_w", "latent_w", "cooling_w", "heating_w")
                ],
                f"{limits['max_m3h']:.1f}",
            ]
        )
        duty = result["outdoor"]
        fresh.append(
            [
                room,
                issue["unit"],
                f"{duty['lps']:.2f}",
                f"{duty['sensible_w']:.1f}",
                f"{duty['latent_w']:.1f}",
                f"{duty['heating_w']:.1f}",
                "Proposed" if "ventilation" in issue else "Not routed",
            ]
        )
    book.rows(
        "Perimeter uncertainty and room sensible duty",
        "A uses external faces and external declarations. B also exposes disputed faces. Voids are unassigned fills across the level. Verify on site.",
        [42, 111, 167, 233, 285, 369, 453, 542, 631, 715],
        [
            "Room",
            "People",
            "Disputes",
            "Voids",
            "A wall m",
            "B wall m",
            "A glass m2",
            "B glass m2",
            "A load W",
            "B load W",
        ],
        sampling,
    )
    book.rows(
        "Local equipment limits",
        "Required with reserve / offered capacity in W. Each duty uses the higher of A and B. Obtain certified simultaneous capacities and operating points.",
        [42, 114, 180, 312, 426, 558, 697],
        ["Room", "Unit", "Sensible", "Latent", "Total cooling", "Heating", "Max m3/h"],
        ratings,
    )
    book.rows(
        "Separate outdoor air treatment",
        "Assumed neutral supply to the room. No heat recovery or fan allowance. Verify intake, delivery and extract independently of recirculation.",
        [42, 141, 235, 336, 450, 553, 671],
        [
            "Room",
            "Local unit",
            "Flow L/s",
            "Sensible W",
            "Latent W",
            "Heating W",
            "Ventilation",
        ],
        fresh,
    )
    if contacts:
        book.rows(
            "Wall contacts requiring review",
            "The opposite side at the IFC cut can reach the open exterior through a cavity. Confirm the thermal boundary and check unassigned openings in the survey.",
            [42, 119, 182, 396, 475, 587, 710],
            [
                "Room",
                "Mark",
                "IFC wall",
                "Length m",
                "Declared",
                "Opposite",
                "Exposed in",
            ],
            contacts,
        )


def exterior_rows(book, r):
    c = r["criteria"]
    critical = next(w for w in r["windows"] if w["id"] == r["critical"])
    book.page(
        "Exterior sound and intake exposure",
        "Screening only. Verify sound power, mounting, wind, local obstructions and actual delivery. No allowance for shielding or reflection.",
    )
    book.text(
        42,
        131,
        f"Window {r['critical']}    /    {r['peak_dba']:.3f} dBA    /    {r['headroom_db']:.3f} dB remaining",
        15,
        True,
        NAVY,
    )
    book.text(
        42,
        154,
        f"Examined {len(r['windows'])} window openings on all surveyed levels. Each source uses its own nearest point in the opening.",
    )
    book.text(
        42,
        173,
        f"Project limit {c['limit_dba']:g} dBA    /    Reserve {c['reserve_db']:g} dB    /    Directivity {c['directivity']:g}    /    Near field below {c['near_m']:g} m    /    Basis {c['basis']}",
    )
    book.text(
        42,
        210,
        f"Maximum alignment {r['maximum_h']} h    /    Project ceiling {c['max_aligned_h']} h per pair",
        15,
        True,
        NAVY,
    )
    book.text(
        42,
        232,
        "Station sensitivity for 8760 hours with all sources on. Count downwind overlap of plan envelopes, including bearing shifts.",
    )
    book.text(
        42,
        251,
        f"Calm {r['calm_h']} h    /    Minimum plan gap {r['minimum_gap_m']:.3f} m    /    Requested {c['intake_gap_m']:g} m    /    No dispersion or re-entry prediction",
    )
    book.text(42, 270, "EPW SHA256 " + c["epw_sha256"], 9, False, MUTED)
    book.bottom = 278
    book.rows(
        "Contributions at the critical opening",
        "Simultaneous A-weighted sound powers. Broadband point approximation with the equipment and hood centres read back from the model.",
        [42, 157, 270, 414, 540, 670],
        ["Mark", "Type", "Power dBA", "Range m", "Level dBA", "Window"],
        [
            [
                k,
                t["role"],
                f"{t['lwa']:g}",
                f"{critical['distances_m'][k]:.3f}",
                f"{critical['contributions_dba'][k]:.3f}",
                critical["id"],
            ]
            for k, t in sorted(r["sources"].items())
        ],
    )
    book.rows(
        "Station wind alignment",
        "Hours by shift in wind direction, clockwise from true north. The gap uses circumscribed plan circles. Elevation difference is intake minus source.",
        [42, 148, 237, 312, 380, 456, 533, 608, 680, 754],
        [
            "Source",
            "Intake",
            "Gap m",
            "Rise m",
            "-10 deg",
            "-5 deg",
            "As read",
            "+5 deg",
            "+10 deg",
            "Max h",
        ],
        [
            [
                p["source"],
                p["intake"],
                f"{p['gap_m']:.3f}",
                f"{p['rise_m']:.3f}",
                *map(str, p["hours"]),
                str(p["worst_h"]),
            ]
            for p in r["paths"]
        ],
    )
    if "options" in r:
        station = r["station"]
        ident = (
            " ".join(
                " ".join(station[k] for k in ("city", "country", "station_id")).split()
            )
            .encode("ascii", "replace")
            .decode()[:60]
            or "See EPW"
        )
        book.rows(
            "Outdoor routes    /    " + ident,
            "Complete options with resolved distances. Copper includes both lines. Rejected positions are calculated alternatives. Check site climate separately.",
            [42, 126, 238, 355, 463, 558, 666],
            ["Option", "Copper m", "Window", "Peak dBA", "Gap m", "Max h", "Decision"],
            [
                [
                    str(i),
                    f"{2 * sum(o['runs_m'].values()):.3f}",
                    o["critical"],
                    f"{o['peak_dba']:.3f}",
                    f"{o['minimum_gap_m']:.3f}",
                    str(o["maximum_h"]),
                    "Selected" if o["selected"] else "Rejected",
                ]
                for i, o in enumerate(r["options"], 1)
            ],
        )
    for level in sorted({w["level"] for w in r["windows"]}):
        book.rows(
            "Window exposure    /    " + level,
            "Each row sums the upper contributions from all sources. Confirm the assessment locations and the near field separately.",
            [42, 156, 285, 408, 538, 680],
            [
                "Opening",
                "Nearest m",
                "Largest source",
                "Level dBA",
                "Together dBA",
                "Spare dB",
            ],
            [
                [
                    w["id"],
                    f"{min(w['distances_m'].values()):.3f}",
                    max(w["contributions_dba"], key=w["contributions_dba"].get),
                    f"{max(w['contributions_dba'].values()):.3f}",
                    f"{w['total_dba']:.3f}",
                    f"{c['limit_dba'] - c['reserve_db'] - w['total_dba']:.3f}",
                ]
                for w in r["windows"]
                if w["level"] == level
            ],
        )


def station_rows(book, z):
    book.rows(
        "Cooling test locations",
        "No field data. Use air-test.json for coordinates and station IDs. Confirm access and instrument calibration. Hold incomplete layouts for a site plan.",
        [42, 153, 283, 416, 558, 679],
        [
            "Room",
            "Revit room ID",
            "Supply ends",
            "Return / extract",
            "Each side L/s",
            "Traverse",
        ],
        [
            [
                key,
                str(r["id"]),
                str(len(r["supply"])),
                str(len(r["extract"])),
                f"{r['target_lps']:.2f}",
                "12 points" if len(r["traverse"]) == 12 else "Site review",
            ]
            for key, r in z["rooms"].items()
        ],
    )
    book.rows(
        "Simultaneous flow measurements",
        "Read the unit and all terminal or weather stations together. Check each end and each balance within 10% of design. Record missing channels.",
        [42, 186, 342, 474, 607],
        ["Circuit", "Unit", "Air path", "End count", "Design L/s"],
        [
            [k, r["unit"], r["system"], str(len(r["ends"])), f"{r['target_lps']:.2f}"]
            for k, r in z["circuits"].items()
        ],
    )
    if z["fans"]:
        book.rows(
            "Fan test settings",
            "Use separate clean and loaded logs at reset speed. Check total pressure rise within 5 Pa as a project screen. Verify the measurement planes.",
            [42, 175, 296, 412, 538, 683],
            [
                "Fan group",
                "Unit",
                "Clean Pa",
                "Speed ratio",
                "Loaded Pa",
                "Speed ratio",
            ],
            [
                [
                    k,
                    r["unit"],
                    f"{r['clean_pa']:.2f}",
                    f"{r['clean_speed']:.4f}",
                    f"{r['loaded_pa']:.2f}",
                    f"{r['loaded_speed']:.4f}",
                ]
                for k, r in z["fans"].items()
            ],
        )


def publish(path, plan, receipt, proof, drawings, comparison, *, annual=None):
    book = Book(path, plan)
    pressure = plan["pressure"]
    checks = plan.get("section_recovery", {})
    raw = plan.get("no_reserve_comparison", {})
    items = receipt["items"]
    ducts = [items[k] for k in plan["ducts"]]
    area = sum(d["mm"] * math.pi * d["m"] / 1000 for d in ducts)
    branches = air_tables.terminal_branches(plan)
    supply = sum(
        items[k]["airflow"]
        for k, t in branches.items()
        if plan["ducts"][t]["system"] == "S"
    )
    book.page(
        "Air system performance review",
        "Selected rooms and connected equipment    /    Quantities from the reopened model    /    Pressure from design calculations",
    )
    for i, (name, val) in enumerate(
        [
            ("ROOMS CHECKED", str(len(proof["enclosures"]))),
            ("SUPPLY AT TERMINALS", f"{supply:.1f} m3/h"),
            ("STRAIGHT DUCT", f"{sum(d['m'] for d in ducts):.2f} m"),
            ("BARE DUCT SURFACE", f"{area:.2f} m2"),
        ]
    ):
        x = 36 + i * 193
        book.band(x, 122, 189, 68, "#E9F3F2")
        book.text(x + 12, 143, name, 8.2, True, TEAL)
        book.text(x + 12, 175, val, 18, True, NAVY, 165)
    book.text(36, 224, "Native checks", 15, True, NAVY)
    book.text(
        36,
        246,
        f"{proof['checked_ports']} physical ports checked     /     {proof['terminal_routes']} terminal paths     /     {proof['condensate_routes']} gravity drain paths     /     {len(drawings)} AutoCAD drawings reopened",
    )
    book.text(36, 266, "Model SHA-256    " + proof["sha256"], 9, False, MUTED)
    book.text(36, 306, "Design assumptions and trade-offs", 15, True, NAVY)
    book.text(
        36,
        328,
        f"Runs upsized for pressure    {sum(len(v['changes']) for v in pressure.values())}     /     Rejected duct sections    {len(checks.get('attempts', []))}"
        + (
            f"     /     Initial room trials rejected    {sum(r['trials'] - len(r['options']) for r in plan['room_layout']['rooms'].values())}"
            if "room_layout" in plan
            else ""
        ),
    )
    if "straight_m2" in raw:
        base = raw["straight_m2"]
        book.text(
            36,
            348,
            f"Without protected reserve    {base:.2f} m2     /     With reserve    {area:.2f} m2     /     Change    {area - base:+.2f} m2 of straight duct surface",
            10,
            True,
            TEAL,
        )
    else:
        book.text(
            36,
            348,
            "The surface comparison without reserve was unavailable."
            if raw
            else "No separate pressure reserve was tested. Check the project allowances.",
        )
    book.text(
        36,
        368,
        "Straight surface excludes fittings and insulation. Verify loaded pressure, fan duty, motor power and balancing with product data.",
    )
    book.text(36, 407, "Open checks", 15, True, ALERT)
    book.text(
        36,
        429,
        f"Review {len(plan['source_pending'])} source items in plan.json and the omitted area register. Inspect all plots, openings, access and construction details.",
    )
    book.text(
        36,
        449,
        "See annual room performance for simulated limits. Verify plant, comfort, acoustics and site delivery separately."
        if annual
        else "This review covers the stated operating point. Check loads, sound, comfort, annual energy and site delivery separately.",
    )
    book.text(
        36,
        469,
        "The schedule values are model duties. This issue contains no field measurements."
        if annual
        else "The schedule values are model duties. This issue contains no field measurements or annual simulation.",
    )
    if pairs := plan.get("reserved_openings"):
        book.text(
            36,
            489,
            f"Reserved paired wall openings    {len(pairs)}    /    Confirm infill, fire and access. Zero transfer assumed between cells.",
            10,
            True,
            ALERT,
        )
    book.text(
        36,
        516,
        "SOURCE RECORD    /    design.json    +    plan.json    +    NativeReview/check.json",
        9,
        True,
        TEAL,
    )

    rows = []
    for key, r in sorted(pressure.items()):
        a = r["final"]
        spare = r["available_pa"] - a["required_pa"] - r.get("reserve_pa", 0)
        baseline = raw.get("required_pa", {}).get(key)
        rows.append(
            [
                key,
                a["critical"],
                f"{a['q_m3h']:.1f}",
                f"{baseline:.2f}" if baseline is not None else "-",
                f"{a['required_pa']:.2f}",
                f"{r['available_pa']:.2f}",
                f"{r.get('reserve_pa', 0):.2f}",
                f"{spare:.2f}",
            ]
        )
    book.rows(
        "Critical pressure paths",
        "Pressure in Pa. Reference uses the same model without the protected reserve. Spare is the balance after deducting that reserve.",
        [43, 183, 324, 407, 492, 574, 656, 733],
        [
            "Circuit",
            "End",
            "m3/h",
            "Reference",
            "Required",
            "Allowance",
            "Reserve",
            "Spare",
        ],
        rows,
    )
    if "fans" in plan:
        fan_rows, margins = [], []
        for tag, fan in sorted(plan["fans"].items()):
            unit = fan["unit"]
            if items[unit]["selection"] != plan["nodes"][unit]["selection"]:
                raise ValueError("Stale fan setting at " + unit)
            for label in ("clean", "loaded"):
                point = fan[label]
                fan_rows.append(
                    [
                        tag,
                        unit,
                        fan["selected"],
                        label,
                        f"{fan['q_m3h']:.1f}",
                        f"{point['pressure_pa']:.2f}",
                        f"{point['speed_ratio']:.1%}",
                        f"{point['electric_w']:.2f}",
                        fan["curve_basis"],
                    ]
                )
            margins.append(
                [
                    tag,
                    " + ".join(fan["circuits"]),
                    f"{fan['initial_clean_pa']:.2f}",
                    f"{fan['full_speed_pa']:.2f}",
                    f"{fan['input_limit_pa']:.2f}",
                    f"{fan['added_filter_pa']:.2f}",
                    f"{fan['reserve_pa']:.2f}",
                    f"{fan['spare_pa']:.2f}",
                ]
            )
        book.rows(
            "Controlled fan duties",
            "Predicted at constant volume using total pressure and fixed overall efficiency. Check the drive, controller and field delivery.",
            [43, 137, 231, 330, 410, 492, 570, 648, 720],
            [
                "Fan",
                "Unit",
                "Option",
                "Filter",
                "m3/h",
                "Pa",
                "Speed",
                "Input W",
                "Curve",
            ],
            fan_rows,
        )
        book.rows(
            "Fan pressure limits",
            "Pa at design flow. Starting loss precedes fan resizing. Spare uses the lower of curve and input limits after loading and reserve.",
            [43, 137, 318, 397, 477, 569, 649, 733],
            [
                "Fan",
                "Series paths",
                "Starting",
                "Curve",
                "Input cap",
                "Filter",
                "Reserve",
                "Spare",
            ],
            margins,
        )
        if "filter_response" in plan:
            filter_rows(book, plan)
    rows = []
    for tag, branch in sorted(
        branches.items(),
        key=lambda pair: (
            plan["room_numbers"][plan["nodes"][pair[0]]["room"]],
            pair[0],
        ),
    ):
        n = plan["nodes"][tag]
        room = plan["room_numbers"][n["room"]]
        run = plan["ducts"][branch]
        study = pressure[run["circuit"]]["final"]
        rows.append(
            [
                room,
                tag,
                run["system"],
                branch,
                f"{items[tag]['airflow']:.1f}",
                f"{items[branch]['mm']:g}",
                f"{items[branch]['m']:.3f}",
                f"{n['loss_pa']:.2f}",
                f"{study['balance_pa'][tag]:.2f}",
            ]
        )
    book.rows(
        "Terminal duties and balancing",
        "S supply   /   E return   /   X extract. End losses use design allowances where no curve is supplied. Verify damper settings on site.",
        [43, 110, 244, 290, 418, 489, 566, 655, 731],
        [
            "Room",
            "Terminal",
            "Air",
            "Branch",
            "m3/h",
            "Dia mm",
            "Length m",
            "End Pa",
            "Add Pa",
        ],
        rows,
    )
    if checks:
        rows = []
        for k, v in sorted(checks["changes"].items()):
            num = next(
                (
                    i + 1
                    for i, r in enumerate(checks["attempts"])
                    if k in r["conflict_mm"]
                ),
                None,
            )
            reason = "Pressure recovery"
            if num:
                reason = checks["attempts"][num - 1]["reason"]
                if not reason.isascii() or len(reason) > 45:
                    reason = "Clash " + str(num)
            rows.append(
                [
                    k,
                    plan["ducts"][k]["circuit"],
                    str(v["before_mm"]),
                    str(v["after_mm"]),
                    reason,
                ]
            )
        book.rows(
            "Revised duct sections",
            "The first pressure solution failed a clearance check. See section_recovery in plan.json for attempted sizes and obstacle identities.",
            [43, 185, 328, 455, 554],
            ["Run", "Circuit", "Rejected layout mm", "Issued mm", "Reason"],
            rows,
        )
    if "services" in plan:
        water = receipt["services"]["items"]
        live = routed_piping.evaluate(plan, water, items)
        rows = []
        for mark, s in sorted(plan["services"]["pipes"].items()):
            line = water[mark]
            rows.append(
                [
                    mark,
                    s["a"],
                    s["b"],
                    line["system"].removeprefix("SS "),
                    f"{line['od_mm']:.2f}",
                    f"{line['bore_mm']:.2f}",
                    f"{line['m']:.3f}",
                    f"{(line['start'][2] - line['end'][2]) * 1000:.1f}",
                ]
            )
        book.rows(
            "External plant connections",
            "Direct runs between equipment faces. Confirm insulation, clearances, outdoor air paths, support, charge and oil return.",
            [43, 173, 307, 437, 539, 605, 671, 741],
            [
                "Line",
                "From",
                "To",
                "Service",
                "OD mm",
                "Bore mm",
                "Length m",
                "Fall mm",
            ],
            rows,
        )
        rows = []
        for key, r in sorted(live.items()):
            if "duty_lph" not in r:
                continue
            basis = plan["service_design"]["groups"][
                plan["service_design"]["selected"][key]["unit"]
            ]["drain"]["basis"]

            def value(k):
                return f"{r[k]:.2f}" if k in r else "-"

            rows.append(
                [
                    r["mark"],
                    basis,
                    value("supply_m3h"),
                    value("coil_lph"),
                    value("latent_kw_th"),
                    value("duty_lph"),
                    f"{r['grade'] * 100:.2f}",
                    value("half_full_lph"),
                ]
            )
        book.rows(
            "Condensate at the design point",
            "Coil duty follows moisture removal where specified. The sizing limit assumes full latent duty. Check the trap and downstream disposal.",
            [43, 174, 271, 362, 450, 545, 638, 712],
            [
                "Drain",
                "Basis",
                "Air m3/h",
                "Coil L/h",
                "Latent kW",
                "Sizing L/h",
                "Grade %",
                "Half-full L/h",
            ],
            rows,
        )
    if comparison and "supply_coverage_change" in comparison:
        from . import outlet_plan

        outlet_plan.change_rows(book, plan, comparison["supply_coverage_change"])
    if comparison and "room_changes" in comparison:
        reselection_rows(book, plan, comparison)
    elif comparison:
        if comparison.get("end_losses"):
            book.rows(
                "Terminal losses after duty changes",
                "Curves are interpolated within the submitted range. Confirm fixed allowances against the new operating volume.",
                [43, 263, 479, 635],
                ["Terminal", "Basis", "Prior Pa", "Issued Pa"],
                [
                    [tag, r["basis"], f"{r['before_pa']:.2f}", f"{r['after_pa']:.2f}"]
                    for tag, r in sorted(comparison["end_losses"].items())
                ],
            )
        if comparison.get("fan_changes"):
            book.rows(
                "Fan changes",
                "Predicted inputs at constant volume with the loaded filter. Confirm the installation against the selected wheel and drive.",
                [43, 154, 269, 386, 508, 630, 722],
                [
                    "Fan",
                    "Previous",
                    "Selected",
                    "Prior m3/h",
                    "Issued m3/h",
                    "Prior W",
                    "Issued W",
                ],
                [
                    [
                        tag,
                        a["selected"],
                        b["selected"],
                        f"{a['q_m3h']:.1f}",
                        f"{b['q_m3h']:.1f}",
                        f"{a['loaded']['electric_w']:.2f}",
                        f"{b['loaded']['electric_w']:.2f}",
                    ]
                    for tag, r in sorted(comparison["fan_changes"].items())
                    for a, b in [(r["before"], r["after"])]
                ],
            )
        adjustments = comparison.get("lowering", {})
        released = {m for item in adjustments.values() for m in item["devices"]}
        rows = []
        for mark, p in sorted(comparison["terminals"].items()):
            a, b = p["before"], p["after"]
            rows.append(
                [
                    mark,
                    "Lower and balance"
                    if mark in released and mark in comparison["automatic_returns"]
                    else "Lower and adjust flow"
                    if mark in released and mark in comparison["requested"]
                    else "Ceiling clearance"
                    if mark in released
                    else "Move and balance"
                    if mark in comparison["automatic_returns"]
                    and mark in comparison["requested"]
                    else "Return balance"
                    if mark in comparison["automatic_returns"]
                    else "Instruction",
                    f"{a['flow_m3h']:.1f}",
                    f"{b['flow_m3h']:.1f}",
                    f"{1000 * math.dist(a['xyz'], b['xyz']):.1f}",
                ]
            )
        book.rows(
            "Changes from the preceding issue",
            f"{comparison['unchanged_terminals']} unchanged terminals checked. Full positions, pressures and linked duct changes are recorded in revision.json.",
            [43, 239, 412, 540, 669],
            ["Terminal", "Basis", "Prior m3/h", "Issued m3/h", "Movement mm"],
            rows,
        )
        if adjustments:
            book.rows(
                "Elevation changes for ceiling clearance",
                "All dimensions in mm. A negative prior gap indicates overlap with the new exclusion. Verify access, supports and connections.",
                [43, 164, 241, 422, 499, 582, 660, 736],
                [
                    "Unit",
                    "Room",
                    "Governing service",
                    "Prior gap",
                    "Required",
                    "Drop",
                    "Allowed",
                    "New gap",
                ],
                [
                    [
                        unit,
                        plan["room_numbers"][row["room"]],
                        row["mark"],
                        *[
                            f"{1000 * row[k]:.1f}"
                            for k in (
                                "before_m",
                                "required_m",
                                "drop_m",
                                "maximum_m",
                                "after_m",
                            )
                        ],
                    ]
                    for unit, row in sorted(adjustments.items())
                ],
            )
        if comparison.get("automatic_returns"):
            book.rows(
                "Return air allocation",
                "Prior shares within each room and unit. Limits refer to the pressure table. Check unverified ranges before balancing on site.",
                [43, 175, 315, 417, 508, 604, 720],
                [
                    "Return",
                    "Unit",
                    "Room",
                    "Prior m3/h",
                    "New m3/h",
                    "Curve basis",
                    "Limit",
                ],
                [
                    [
                        mark,
                        item["unit"],
                        plan["room_numbers"][item["room"]],
                        f"{item['before_m3h']:.1f}",
                        f"{item['after_m3h']:.1f}",
                        item["curve_basis"],
                        item["bound"] or "-",
                    ]
                    for mark, item in sorted(comparison["automatic_returns"].items())
                ],
            )
        if comparison.get("moved_joints"):
            offsets = []
            for name, item in sorted(comparison["moved_joints"].items()):
                dx, dy, dz = [
                    1000 * (y - x)
                    for x, y in zip(item["before"], item["after"], strict=True)
                ]
                offsets.append(
                    [
                        name,
                        str(len(item["ducts"])),
                        f"{dx:+.1f}",
                        f"{dy:+.1f}",
                        f"{math.hypot(dx, dy, dz):.1f}",
                    ]
                )
            book.rows(
                "Fittings moved to keep branches aligned",
                "Travel includes any change of elevation. See the unit drop for lowered systems. Verify access, openings, hangers and fittings."
                if adjustments
                else "Offsets in survey coordinates from the reopened models. Check hangers, access, openings and fittings at the new positions.",
                [43, 239, 412, 540, 669],
                ["Joint", "Connected runs", "East mm", "North mm", "Travel mm"],
                offsets,
            )
    if plan.get("ceiling_reserves"):
        zones = []
        for room, v in sorted(plan["ceiling_reserves"].items()):
            actual = proof["ceiling_reserves"][room]
            zones.append(
                [
                    plan["room_numbers"][room],
                    str(actual["id"]),
                    v["basis"],
                    f"{actual['soffit_m']:+.3f}",
                    f"{actual['underside_m']:+.3f}",
                    f"{1000 * (actual['soffit_m'] - actual['underside_m']):.1f}",
                    v["limiting_mark"],
                    f"{v['clearance_m'] * 1000:.1f}",
                ]
            )
        book.rows(
            "Overhead exclusions by room",
            "IFC ceiling surfaces restrict service height. Depth is the excluded space in mm. Check actual thickness, supports and access."
            if ceiling_reserve.surveyed(plan)
            else "RVT solid elevations in survey metres. Depth and design gap in mm. Confirm the soffit, supports and insulation before installation.",
            [43, 110, 198, 276, 356, 430, 495, 738],
            [
                "Room",
                "Revit ID",
                "Basis",
                "Soffit",
                "Limit",
                "Depth",
                "Governing service",
                "Gap",
            ],
            zones,
        )
        if any("model" in row for row in proof["ceiling_reserves"].values()):
            book.rows(
                "Reopened service heights",
                "Top elevations in m. Gaps in mm. Design checks use the full envelope. Revit solids exclude unmodelled insulation and supports.",
                [43, 143, 265, 385, 499, 608, 729],
                [
                    "Room",
                    "Members",
                    "Design top",
                    "Model top",
                    "Design gap",
                    "Model gap",
                    "Required",
                ],
                [
                    [
                        plan["room_numbers"][room],
                        str(len(data["top_by_mark_m"])),
                        f"{spec['underside_m'] - spec['clearance_m']:+.3f}",
                        f"{data['top_m']:+.3f}",
                        f"{spec['clearance_m'] * 1000:.1f}",
                        f"{data['gap_m'] * 1000:.1f}",
                        f"{spec['minimum_clearance_m'] * 1000:.1f}",
                    ]
                    for room, spec in sorted(plan["ceiling_reserves"].items())
                    for data in [proof["ceiling_reserves"][room]["model"]]
                ],
            )
    if any(level.get("air_openings") for level in plan.get("levels", [])):
        rows = []
        for level in plan["levels"]:
            for cut in level.get("air_openings", []):
                width, height, centre, depth = receipt["survey"]["air_openings"][
                    cut["probe"]
                ]
                rows.append(
                    [
                        cut["duct"],
                        cut["wall"],
                        f"{cut['envelope_mm']:g}"
                        if "pipe" in cut
                        else f"{receipt['items'][cut['duct']]['mm']:g}",
                        f"{cut['opening_m'] * 1000:.2f}",
                        f"{width * 1000:.2f}",
                        f"{height * 1000:.2f}",
                        f"{depth * 1000:.2f}",
                        f"{cut['centre_m'][2] * 1000:.2f}",
                    ]
                )
        mixed = any(
            "pipe" in c
            for level in plan["levels"]
            for c in level.get("air_openings", [])
        )
        book.rows(
            "Service crossings in the reopened model"
            if mixed
            else "Duct crossings in the reopened model",
            "All in mm. D is duct bore or reserved pipe diameter including insulation or collar. Allow for drain fall. Check structure and fire stopping."
            if mixed
            else "All dimensions in mm. Confirm the wall structure, sleeves, insulation and fire stopping. See M-401 onwards for surveyed coordinates.",
            [42, 186, 259, 326, 410, 504, 600, 698],
            [
                "Run" if mixed else "Duct",
                "Wall",
                "D" if mixed else "Bore",
                "Proposed",
                "Width",
                "Height",
                "Depth",
                "Centre Z",
            ],
            rows,
        )
    if pairs := plan.get("reserved_openings"):
        readings = receipt["survey"]["service_openings"]
        probes = {
            v["guid"]: v
            for level in plan["levels"]
            for v in level.get("service_openings", [])
        }
        ids = {
            v["cell"]: plan["room_numbers"][k] for k, v in plan["room_cells"].items()
        }
        records = []
        for i, pair in enumerate(pairs, 1):
            for cell, guid in zip(pair["cells"], pair["openings"], strict=True):
                name = probes[guid]["probe"]
                v = readings[name]
                records.append(
                    [
                        str(i),
                        ids[cell],
                        name,
                        f"{v[0] * 1000:.1f}",
                        f"{(v[1] - 0.01) * 1000:.1f}",
                        f"{v[3] * 1000:.1f}",
                        f"{v[4] * 1000:.1f}",
                        f"{pair['cavity_m'] * 1000:.1f}",
                    ]
                )
        book.rows(
            "Paired wall cuts in the reopened model",
            "Dimensions in mm. Each leaf is checked separately. Cavity from the IFC. Confirm infill and fire strategy before design use.",
            [42, 100, 220, 315, 416, 510, 618, 716],
            ["Pair", "Room", "Void", "Width", "Height", "Jamb A", "Jamb B", "Cavity"],
            records,
        )
    if edges := plan.get("soffit_edges"):
        rows = []
        for key, edge in sorted(edges.items()):
            rec = proof["soffit_edges"][key]
            rows.append(
                [
                    plan["room_numbers"][key],
                    f"{1000 * edge['length_m']:.2f}",
                    f"{1000 * edge['width_m']:.2f}",
                    f"{1000 * edge['clearance_m']:.1f}",
                    rec["nearest"],
                    f"{1000 * rec['distance_m']:.1f}",
                    "Review",
                ]
            )
        book.rows(
            "Unverified soffit edges",
            "Dimensions in mm. Extra clearance is added to the uncovered strip. Check the slab edge and thermal continuity on site.",
            [42, 119, 232, 337, 436, 604, 706],
            [
                "Room",
                "Length",
                "Width",
                "Extra",
                "Nearest mark",
                "Gap to strip",
                "Status",
            ],
            rows,
        )
    if study := plan.get("room_layout"):
        rooms = []
        clearance = []
        for key, values in study["issued"].items():
            task = study["rooms"][key]
            identity = plan["room_numbers"][key]
            rooms.append(
                [
                    identity,
                    values["unit"],
                    f"{task['area_m2']:.2f}",
                    f"{task['load_w']:.1f}",
                    f"{task['required_w']:.1f}",
                    f"{values['sensible_w']:.1f}",
                    str(values["pairs"]),
                    f"{task['required_m3h']:.1f}",
                    f"{values['scheduled_m3h']:.1f}",
                ]
            )
            clearance.append(
                [
                    identity,
                    values["unit"],
                    str(len(task["options"])),
                    f"{values['straight_m']:.3f}",
                    str(values["joints"]),
                    f"{values['worst_pa']:.2f}",
                    f"{values['max_plan_distance_m']:.3f}",
                    f"{values['separation_m']:.3f}",
                    f"{values['access']['depth_m']:.3f}",
                ]
            )
        book.rows(
            "Local recirculation duty",
            "Sensible duty under assumed perimeter and use conditions. See separate thermal checks. Verify equipment ratings, fan curves and power."
            if "thermal" in study["brief"]
            else "Sensible duty and equipment limits from the input assumptions. Ventilation, latent load, fan curves and power require separate checks.",
            [42, 117, 183, 253, 337, 428, 511, 577, 689],
            [
                "Room",
                "Unit",
                "m2",
                "Load W",
                "With margin W",
                "Unit W",
                "Pairs",
                "Min m3/h",
                "Issued m3/h",
            ],
            rooms,
        )
        book.rows(
            "Room layout checks",
            "Recirculation only. Options at initial sizing and distances in plan. Verify throw, noise, access and delivery separately.",
            [42, 113, 174, 247, 322, 393, 489, 595, 702],
            [
                "Room",
                "Unit",
                "Options",
                "Duct m",
                "Joints",
                "Worst Pa",
                "Farthest m",
                "S to R m",
                "Bay m",
            ],
            clearance,
        )
        if "supply_outlets" in study["brief"]:
            from . import outlet_schedule, outlet_plan

            outlet_schedule.report(book, study, receipt)
            outlet_plan.report(book, plan)
        if "thermal" in study["brief"]:
            thermal_tables(book, plan, study)
        if "ventilation" in study["brief"]:
            ventilation_tables(book, plan, study)
        if "plant" in study["brief"]:
            pairs = []
            for key in study["brief"]["plant"]:
                record = study["issued"][key]["plant"]
                req = study["rooms"][key]["thermal"]["required"]
                pairs.append(
                    [
                        plan["room_numbers"][key],
                        record["unit"],
                        record["targets"]["dx"],
                        record["targets"]["drain"],
                        record["wall"],
                        *[
                            f"{req[k]:.1f} / {record['ratings'][k]:.1f}"
                            for k in ("cooling_w", "heating_w")
                        ],
                    ]
                )
            book.rows(
                "Local plant pairing",
                "Room demand with reserve / proposed outdoor capacity in W. Check compatibility, access, wind, sound and supports. Verify drainage downstream.",
                [42, 124, 204, 301, 394, 480, 646],
                [
                    "Room",
                    "Indoor",
                    "Outdoor",
                    "Air break",
                    "Wall",
                    "Total cooling",
                    "Heating",
                ],
                pairs,
            )
            passage_rows(book, plan, study)
    if "exterior" in plan:
        exterior_rows(book, plan["exterior"])
        if recovered := plan.get("facade_recovery"):
            before = recovered["before"]
            current = plan["exterior"]
            selected = recovered["trials"][-1]
            book.rows(
                "Facade relocation",
                "Calculated on the same station record. Confirm local dispersion, noise and actual airflow. The initial arrangement failed the project screen.",
                [42, 145, 252, 369, 489, 596, 702],
                ["Stage", "Hood", "X m", "Y m", "Copper m", "Peak dBA", "Max h"],
                [
                    [
                        label,
                        mark,
                        *[f"{v:.3f}" for v in case["sources"][mark]["xyz"][:2]],
                        f"{2 * sum(runs.values()):.3f}",
                        f"{case['peak_dba']:.3f}",
                        str(case["maximum_h"]),
                    ]
                    for mark in sorted(selected["moved"])
                    for label, case, runs in (
                        ("Rejected", before, before["runs_m"]),
                        ("Issued", current, current["options"][-1]["runs_m"]),
                    )
                ],
            )
    if "room_layout" in plan:
        from . import routed_measurements

        station_rows(book, routed_measurements.stations(plan, receipt, proof))
    if annual:
        from . import routed_seasons

        if comparison and "annual_change" in comparison:
            from . import routed_impact

            routed_impact.pages(book, plan, annual, comparison["annual_change"])

        routed_seasons.pages(book, plan, annual)
    return book.finish()
