"""Draw and verify the new outdoor-air paths after native model reopening."""

import shapely as sh
from bsa.field import spaces
from bsa.plant import bank_annotation, bank_exhaust_sheet, bank_sheet, bank_space
from bsa.plant.sheet_template import Page
from . import sanitary_sheets

TITLE = "Dedicated outdoor supply and exhaust"


def groups(vent):
    values = sorted(
        vent["circuits"].values(),
        key=lambda c: (c["entry"]["zone"], c["entry"]["code"]),
    )
    if len(values) > 594:
        raise ValueError("Ventilation register exceeds the available sheets")
    page = 301
    for wet in (False, True):
        subset = [v for v in values if bool(v["entry"].get("sanitary")) == wet]
        for i in range(0, len(subset), 6):
            if page > 399:
                raise ValueError("Ventilation plan overflow")
            yield f"M-{page:03d}", subset[i : i + 6]
            page += 1


def fields(c):
    e = c["entry"]
    k = e["terminal"]
    cut = c["cut"]
    duty = c["duty"]
    duct = c["network"]["ducts"]["B" + k]
    return [
        k,
        e["zone"],
        e["fan"],
        duty["fan"],
        e["hood"],
        f"{duct['q']:.2f}",
        f"{duct['mm']:g}",
        f"{duty['balance_pa']:.2f}",
        f"{duty['required_pa']:.1f}",
        f"{duty['loaded_pa']:.1f}",
        f"{duty['margin_pa']:.2f}",
        cut["wall"],
        f"{cut['opening_m'] * 1000:g}",
        *(f"{v * 1000:.1f}" for v in cut["centre_m"]),
        f"{cut['depth_m'] * 1000:g}",
    ]


def notes(vent):
    if "hood_allowance" in vent["noise"]:
        study = vent["noise"]["hood_allowance"]
        spacing = [
            f"Intake to exhaust    {vent['hood_spacing_m']:.3f} m    /    {study['hood_spacing_m']:.3f} m min",
            f"Intake to condenser    {vent['discharge_spacing_m']:.3f} m    /    {study['discharge_spacing_m']:.3f} m min",
            f"Window bound    {vent['noise']['worst_dba']:.2f} dBA    /    {study['noise']['worst_dba']:.2f} dBA max",
        ]
    else:
        spacing = [
            f"Nearest intake to exhaust    {vent['hood_spacing_m']:.2f} m",
            f"Nearest intake to condenser    {vent['discharge_spacing_m']:.2f} m",
            f"Combined window bound    {vent['noise']['worst_dba']:.2f} dBA",
        ]
    return [
        f"Supply    {vent['outdoor_lps']:.2f} L/s     /    Exhaust    {vent['exhaust_lps']:.2f} L/s",
        f"Clean    {vent['clean_w']:.2f} W     /    Loaded    {vent['loaded_w']:.2f} W",
        f"Least pressure margin    {vent['least_margin_pa']:.2f} Pa after reserve",
        *spacing,
    ]


def setout(vent):
    study = vent["noise"].get("hood_allowance")
    if not study:
        return []
    return [
        f"Hood travel +/- {1000 * study['travel_m']:g} mm along each exterior duct.",
        f"Rebalance on site. Least trim left    {study['least_balance_pa']:.2f} Pa.",
    ]


def sheets(m, level, vent):
    base = spaces.parse(m)[level["id"]]
    outlines = [obj["p"] for obj in base]
    for c in vent["circuits"].values():
        outlines.extend(p for _, p, _, _ in bank_space.solids(c["network"]))
    x, y, u, v = sh.total_bounds(outlines)
    scale = next(
        (
            s
            for s in (40, 50, 60, 75, 100, 125, 150, 200)
            if (u - x) * 1000 / s <= 504 and (v - y) * 1000 / s <= 253
        ),
        None,
    )
    if not scale:
        raise ValueError("Separate the ventilation plan into smaller viewports")
    result = {}
    for tag, subset in groups(vent):
        page = Page(
            m,
            tag,
            "01    " + TITLE,
            scale,
            ((x + u) * 500 - 292 * scale, (y + v) * 500 - 374 * scale),
        )
        page.text(
            14,
            538,
            "VS    Outside air      VX    Direct exhaust      WX    WC exhaust      TG    Transfer grille      IP    Duct opening      See transfer schedule for room balance."
            if "sanitary" in vent
            else (
                "VS    /    Outside air to room      VX    /    Room to atmosphere      "
                + "Zones "
                + ", ".join(sorted({c["entry"]["zone"] for c in subset}))
                + f"      See M-301 to M-{300 + (len(vent['circuits']) + 5) // 6} for all rooms. Check outdoor access."
            )
            if len(vent["circuits"]) > 6
            else "VS    /    Outside air to room      VX    /    Room to atmosphere      Separate from recirculation on M-001. Check site exposure, penetrations and access.",
        )
        page.line(576, 534, 576, 217)
        page.line(6, 217, 830, 217)
        for obj in base:
            if obj["category"] == "area":
                continue
            for p in sh.get_parts(obj["p"]):
                if p.geom_type == "Polygon":
                    page.poly(
                        [page.world(*a) for a in list(p.exterior.coords)[:-1]],
                        "A-WALL" if obj["kind"] == "WALL" else "A-OPEN",
                    )
        page.line(17, 483, 17, 508, "H-UNIT")
        bank_exhaust_sheet.arrow(page, 17, 508, 0, 1, "H-UNIT")
        page.text(11, 512, "+Y", 3.5, True)
        anchors = {}
        paths = []
        for c in subset:
            bank_exhaust_sheet.route(page, c, anchors)
            e = c["entry"]
            paths.append((page.world(*c["cut"]["centre_m"][:2]), anchors[e["hood"]]))
        limits = (10, 224, 568, 530)
        bank_annotation.branch_annotations(page, anchors, paths, limits)
        page.text(
            586,
            512,
            "02    All ventilation paths"
            if "sanitary" in vent
            else "02    All ventilation pairs",
            5,
            True,
        )
        for i, line in enumerate(notes(vent)):
            page.text(586, 488 - i * 17, line, 3.6, i == 0)
        page.text(586, 374, "03    Design conditions", 5, True)
        for i, line in enumerate(
            [
                "Dedicated constant-volume fans. No heat recovery.",
                "Outdoor air enters occupied rooms untreated."
                if "sanitary" in vent
                else "Outdoor air enters each room without pretreatment.",
                "Clean pressure includes the scheduled balancing loss.",
                *(
                    setout(vent)
                    or [
                        "Filters increase the head at constant design volume.",
                        "Check grilles, noise, supports and local control on site.",
                    ]
                ),
                "WS is the square wall cut. Verify fire protection.",
                "Wall to hood centres. Survey coordinates in mm.",
                "Review design only. No field readings included.",
            ]
        ):
            page.text(586, 351 - i * 16, line, 3.4)
        page.text(14, 197, "04    Room and fan duties", 5, True)
        page.text(
            301,
            197,
            "Pressures in Pa    /    BAL is the balancing loss    /    SPARE follows filter loading and reserve.",
            3.5,
        )
        page.table(
            14,
            175,
            807,
            [
                1,
                47,
                84,
                135,
                175,
                226,
                270,
                311,
                360,
                410,
                458,
                501,
                551,
                591,
                648,
                705,
                760,
            ],
            [
                "OUTLET",
                "ZONE",
                "FAN",
                "TYPE",
                "HOOD",
                "m3/h",
                "D mm",
                "BAL",
                "CLEAN",
                "LOADED",
                "SPARE",
                "WALL",
                "WS",
                "X",
                "Y",
                "Z",
                "DEPTH",
            ],
            [fields(c) for c in subset],
            16,
        )
        result[tag] = page.doc
    result.update(sanitary_sheets.sheets(m, vent))
    if "sanitary" in vent:
        from . import sanitary_elevations

        result.update(sanitary_elevations.sheets(m, vent, 301 + len(result)))
    return result


def performance(c):
    d = c["duty"]
    e = c["entry"]
    return [
        e["zone"],
        e["terminal"],
        e["fan"],
        e["hood"],
        f"{c['read_lps']:.2f}",
        *(
            f"{d[k]:.2f}"
            for k in (
                "path_pa",
                "balance_pa",
                "required_pa",
                "loaded_pa",
                "available_pa",
                "reserve_pa",
                "margin_pa",
            )
        ),
    ]


def annual_line(result):
    return f"Clean fans    {result['operating_h']} h    /    {result['ventilation_kwh']:.2f} kWh included in the HVAC total"


def pages(vent, summary, config, page, row, txt, ink, rust):
    for tag, subset in groups(vent):
        page(
            TITLE + "    /    " + tag,
            "Reopened room terminals. Pressures in Pa at the controlled volume. Loaded duties include the additional filter resistance.",
        )
        xs = [40, 91, 146, 214, 287, 351, 412, 472, 535, 601, 667, 737]
        row(
            123,
            xs,
            [
                "Zone",
                "Outlet",
                "Fan",
                "Weather",
                "L/s",
                "Path",
                "Balance",
                "Clean",
                "Loaded",
                "Limit",
                "Reserve",
                "Spare",
            ],
            True,
        )
        for i, c in enumerate(subset):
            row(148 + i * 17, xs, performance(c))
        txt(37, 266, "Selected rooms    /    All ventilation circuits", 13, ink, True)
        for i, line in enumerate(notes(vent)):
            txt(37 + (i % 2) * 392, 290 + (i // 2) * 20, line, 10, ink)
        txt(37, 356, annual_line(summary), 11, ink, True)
        txt(
            37,
            379,
            "Zone exhaust includes WC transfers. Intake fan heat enters the annual model. Loaded power is a separate check."
            if "sanitary" in vent
            else "Direct intake and exhaust with equal fan duty. The annual model includes intake fan heat. Loaded power is a separate check.",
            10,
        )
        txt(
            37,
            398,
            "Window sound includes condensers, ventilation fans and weather hoods. Check re-entry, frost, room jets and indoor noise separately.",
            10,
        )
        adjustments = setout(vent)
        if adjustments:
            txt(37, 418, "    ".join(adjustments), 10, ink, True)
            txt(
                37,
                436,
                "Minima use horizontal centre distances. The upper sound bound allows each hood to approach a window independently.",
                10,
            )
        for i, source in enumerate(
            (config, config["system"], config["filter_loading"])
        ):
            txt(
                37,
                453 + 15 * i if adjustments else 426 + 20 * i,
                source["basis"].upper() + "    /    " + source["source"],
                9,
            )
        txt(
            37,
            508,
            "Confirm access, support, weather protection, wall strength, fire stopping, fan controls and delivered outdoor air before use.",
            10,
            rust,
            True,
        )

    sanitary_sheets.pages(vent, page, row, txt, ink, rust)


def verify_report(text, vent, summary):
    body = " ".join(text.split())
    sanitary_sheets.verify_report(body, vent)
    for tag, subset in groups(vent):
        for line in [
            TITLE + " / " + tag,
            annual_line(summary),
            *notes(vent),
            *setout(vent),
        ]:
            if " ".join(line.split()) not in body:
                raise ValueError("Missing ventilation evidence " + tag)
        for c in subset:
            if body.count(" ".join(performance(c))) != 1:
                raise ValueError("Ventilation report row " + c["entry"]["terminal"])


def replay(root, info, m, level, vent):
    from bsa import drawing_document
    from bsa.plant.issue import digest
    from .revision import read, load

    expected = sheets(m, level, vent) if vent else {}
    if sorted(
        e["sheet"] for e in info["sheets"] if e["sheet"].startswith("M-3")
    ) != sorted(expected):
        raise ValueError("Missing or unexpected ventilation sheet")
    for tag, doc in expected.items():
        src = load(root, tag + ".json")
        path = load(root, tag + "/Drawing.dwg")
        if (
            digest(path) != info["sha256"][tag]
            or read(src) != doc
            or not drawing_document.verify(src, path.parent)["native_reopen_pass"]
        ):
            raise ValueError("Changed ventilation drawing " + tag)
        bank_sheet.verify(doc, load(root, tag + "/reopened/source-export.dxf"))
