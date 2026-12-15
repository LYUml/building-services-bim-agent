"""Independent ventilation plans with transfer openings, pressure and noise registers."""

from functools import partial
import math
import textwrap

import shapely as sh

from bsa.field import spaces
from . import bank_annotation
from .bank_sheet import Page
from .bank_space import solids
from .bank_schematic import arrow


def sheets(live):
    if "separate_exhaust" not in live:
        return {}
    n = len(live["separate_exhaust"]["circuits"])
    return {f"M-{301 + i // 6}": partial(plate, start=i) for i in range(0, n, 6)}


def route(page, c, anchors):
    e = c["entry"]
    net = c["network"]
    layer = "H-SUPPLY" if e["code"] == "S" else "H-EXTRACT"
    for key, p, _, _ in solids(net):
        coords = [page.world(*pt) for pt in list(p.exterior.coords)[:-1]]
        if key in net["ducts"]:
            page.poly(coords, layer)
        else:
            page.poly(coords, "H-UNIT")
            if key == e["fan"]:
                for i in (0, 1):
                    page.line(*coords[i], *coords[i + 2], "H-UNIT")
    for key in (e["terminal"], e["fan"], e["hood"]):
        anchors[key] = page.world(*net["nodes"][key]["xyz"][:2])
    duct = net["ducts"]["B" + e["terminal"]]
    a, b = [page.world(*duct[k][:2]) for k in ("start", "end")]
    length = math.dist(a, b)
    dx, dy = [(v - u) / length for u, v in zip(a, b, strict=True)]
    arrow(page, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, dx, dy, layer)
    return a, b


def plate(m, level, live, *, start):
    aux = live["separate_exhaust"]
    circuits = aux["circuits"]
    subset = list(circuits.values())[start : start + 6]
    base = spaces.parse(m)[level["id"]]
    polys = [e["p"] for e in base]
    for c in circuits.values():
        polys.extend(p for _, p, _, _ in solids(c["network"]))
    x, y, u, v = sh.total_bounds(polys)
    scale = next(
        (
            s
            for s in (40, 50, 60, 75, 100, 125, 150, 200)
            if (u - x) * 1000 / s <= 518 and (v - y) * 1000 / s <= 277
        ),
        None,
    )
    if not scale:
        raise ValueError("Split independent ventilation into smaller viewports")
    page = Page(
        m,
        f"M-{301 + start // 6}",
        "01    Makeup air and sanitary exhaust",
        scale,
        ((x + u) * 500 - 292 * scale, (y + v) * 500 - 374 * scale),
    )
    page.text(
        14,
        538,
        "Ventilation only    /    PS outside air to donor    /    PX sanitary exhaust to atmosphere    /    Do not connect to the room return system",
        3.5,
    )
    page.line(576, 534, 576, 217)
    page.line(6, 217, 830, 217)
    for obj in base:
        if obj["category"] == "area":
            continue
        for p in sh.get_parts(obj["p"]):
            page.poly(
                [page.world(*a) for a in list(p.exterior.coords)[:-1]],
                "A-WALL" if obj["kind"] == "WALL" else "A-OPEN",
            )
    page.line(17, 483, 17, 508, "H-UNIT")
    arrow(page, 17, 508, 0, 1, "H-UNIT")
    page.text(11, 512, "+Y", 3.5, True)
    anchors = {}
    paths = [route(page, c, anchors) for c in subset]
    page.text(586, 512, "02    Proposed transfer paths", 5, True)
    tags = {c["entry"]["guid"]: c["entry"] for c in circuits.values()}
    rows = []
    for c in subset:
        e = c["entry"]
        if e["code"] == "X":
            pair = aux["transfers"][e["guid"]]
            door = pair["transfer"]
            x, y = page.world(*door["centre_m"])
            key = "T" + e["terminal"][2:]
            page.poly([(x - 2.6, y), (x, y - 2.6), (x + 2.6, y), (x, y + 2.6)], "H-CUT")
            anchors[key] = (x, y)
            rows.append(
                [
                    key,
                    tags[pair["donor"]]["room"],
                    e["room"],
                    door["element"],
                    f"{pair['transfer_lps'] * 3.6:g}",
                    door["required_free_cm2"],
                ]
            )
    limits = (10, 224, 568, 530)
    ink = bank_annotation.dimensions(page, paths, limits)
    bank_annotation.tags(page, anchors, limits, ink)
    page.table(
        586,
        491,
        235,
        [1, 35, 70, 104, 162, 200],
        ["MARK", "FROM", "TO", "DOOR", "m3/h", "cm2"],
        rows,
        14,
    )
    page.text(586, 373, "Use the net free area. No existing gap credited.", 3.5, True)
    page.text(586, 359, "Door grilles need fire and acoustic review.", 3.5)
    page.text(586, 337, "03    Separate air duty", 5, True)
    page.text(
        586,
        317,
        f"Outside air and discharge    /    {aux['extract_lps'] * 3.6:g} m3/h each",
        3.6,
        True,
    )
    page.text(
        586,
        300,
        f"Clean    {aux['clean_w']:.2f} W       Loaded    {aux['loaded_w']:.2f} W",
        3.6,
    )
    page.text(
        586, 285, f"Least loaded margin after reserve    {aux['margin_pa']:.2f} Pa", 3.6
    )
    page.text(586, 266, "WS is the square wall opening. Confirm structure.", 3.4)
    page.text(586, 251, "Survey axes in mm. Branch length between ports.", 3.4)
    page.text(586, 236, "Check frost, weather entry, drainage and service access.", 3.4)
    page.text(14, 197, "04    Fan selection and wall openings", 5, True)
    page.text(
        363,
        197,
        "Fan pressure in Pa    /    Combined outdoor sound on M-401 when studied",
        3.5,
    )
    listing = []
    for c in subset:
        entry = c["entry"]
        tag = entry["terminal"]
        cut = c["cut"]
        neck = c["network"]["ducts"]["B" + tag]
        p = c["duty"]
        listing.append(
            [
                tag,
                entry["room"],
                entry["fan"],
                p["fan"],
                entry["hood"],
                f"{neck['q']:g}",
                f"{neck['mm']:g}",
                f"{p['required_pa']:.2f}",
                f"{p['loaded_pa']:.2f}",
                f"{p['available_pa']:.2f}",
                f"{p['reserve_pa']:g}",
                cut["wall"],
                f"{1000 * cut['opening_m']:g}",
                *(f"{1000 * x:.1f}" for x in cut["centre_m"]),
                f"{1000 * cut['depth_m']:g}",
            ]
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
            "ROOM",
            "FAN",
            "TYPE",
            "HOOD",
            "m3/h",
            "D mm",
            "CLEAN",
            "LOADED",
            "CAP",
            "RESERVE",
            "WALL",
            "WS",
            "X",
            "Y",
            "Z",
            "DEPTH",
        ],
        listing,
        16,
    )
    return page.doc


def pages(live, page, text, row, checks):
    aux = live["separate_exhaust"]
    circuits = list(aux["circuits"].values())
    tags = {c["entry"]["guid"]: c["entry"] for c in circuits}
    receiver = live.get("heat_rejection", {}).get("combined", {})
    at = next(
        (
            pt["contributions_dba"]
            for pt in receiver.get("windows", [])
            if pt["id"] == receiver["critical"]
        ),
        {},
    )
    for start in range(0, len(circuits), 8):
        title = "Separate makeup and sanitary exhaust"
        page(
            title,
            "No sanitary air enters the shared return. Outdoor makeup serves unconditioned rooms during the common operating schedule.",
        )
        checks.append(title)
        text(
            36,
            122,
            f"Whole floor auxiliary duty     {aux['extract_lps']:.2f} L/s each way     /     Fans {aux['clean_w']:.2f} W clean and {aux['loaded_w']:.2f} W loaded",
            11,
            True,
        )
        cols = [40, 110, 174, 237, 298, 363, 426, 489, 549, 618, 685, 750]
        row(
            151,
            cols,
            [
                "Outlet",
                "Room",
                "Fan",
                "Type",
                "L/s",
                "Clean",
                "Loaded",
                "Cap",
                "Reserve",
                "Spare",
                "Fan Lw",
                "Hood Lw",
            ],
            True,
        )
        for j, c in enumerate(circuits[start : start + 8]):
            e, p = c["entry"], c["duty"]
            row(
                172 + 18 * j,
                cols,
                [
                    e["terminal"],
                    e["room"],
                    e["fan"],
                    p["fan"],
                    f"{e['lps']:.2f}",
                    *(
                        f"{p[k]:.2f}"
                        for k in (
                            "required_pa",
                            "loaded_pa",
                            "available_pa",
                            "reserve_pa",
                            "margin_pa",
                            "fan_lwa",
                            "hood_lwa",
                        )
                    ),
                ],
            )
            checks.append(e["fan"])
        text(
            36,
            322,
            "Pressure in Pa, sound power in dBA. Loaded spare is the curve pressure less resistance and reserve. Controlled flow is assumed.",
            9,
        )
        row(
            350,
            [40, 145, 254, 377, 473, 581, 699],
            [
                "Transfer",
                "Donor",
                "To room",
                "IFC door",
                "Flow L/s",
                "Free cm2",
                "Rate basis",
            ],
            True,
        )
        i = 0
        for c in circuits[start : start + 8]:
            e = c["entry"]
            if e["code"] != "X":
                continue
            pair = aux["transfers"][e["guid"]]
            door = pair["transfer"]
            row(
                370 + 15 * i,
                [40, 145, 254, 377, 473, 581, 699],
                [
                    "T" + e["terminal"][2:],
                    tags[pair["donor"]]["room"],
                    e["room"],
                    door["element"],
                    f"{pair['transfer_lps']:.2f}",
                    str(door["required_free_cm2"]),
                    str(len(pair["fixtures"])) + " fixtures"
                    if pair["fixtures"]
                    else "Compartment",
                ],
            )
            i += 1
        if "annual" in live:
            text(
                36,
                497,
                f"Included once in total HVAC electricity    /    {live['annual']['separate_fans_kwh']:.2f} kWh for auxiliary fans. No tempering or comfort credit for these rooms.",
                9,
                True,
            )
        text(
            36,
            517,
            "Verify fixture counts, frost protection, weather exposure, actual transfer direction and leakage. Door grilles require fire and acoustic review.",
            9,
        )
        text(
            36,
            535,
            "Fan sizing and opening placement are proposals. Check actual products, minimum speeds, efficiency, controls and service access.",
            9,
        )
    page(
        "Separate ventilation evidence",
        "Duty basis and radiated components. Combined levels include all concurrent sources when the outdoor check is enabled.",
    )
    checks.append("Separate ventilation evidence")
    notes = []
    for topic, kind, source in (
        ("Air", aux["duty_basis"], aux["duty_source"]),
        ("Fan", aux["basis"], aux["source"]),
    ):
        notes.extend(textwrap.wrap(f"{topic} / {kind} / {source}", 106))
    if len(notes) > 6:
        notes = notes[:5] + [
            "See the task and fan source fields in performance.json for the complete notes."
        ]
    for i, line in enumerate(notes):
        text(36, 120 + i * 14, line, 9)
    if at:
        text(
            36,
            213,
            "Governing window     "
            + receiver["critical"]
            + "     /     Contributions in dBA. Combine acoustic energy across all sources.",
            10,
            True,
        )
        cols = [40, 163, 278, 412, 562, 694]
        row(241, cols, ["Casing", "LwA", "At window", "Hood", "LwA", "At window"], True)
        for i, c in enumerate(circuits):
            if i and i % 14 == 0:
                page(
                    "Separate outdoor sound",
                    "Continued contributions at " + receiver["critical"],
                )
                row(
                    241,
                    cols,
                    ["Casing", "LwA", "At window", "Hood", "LwA", "At window"],
                    True,
                )
            e, p = c["entry"], c["duty"]
            row(
                263 + 19 * (i % 14),
                cols,
                [
                    e["fan"],
                    f"{p['fan_lwa']:g}",
                    f"{at[e['fan']]:.2f}",
                    e["hood"],
                    f"{p['hood_lwa']:g}",
                    f"{at[e['hood']]:.2f}",
                ],
            )
    else:
        text(
            36,
            220,
            "Concurrent exterior sound has not been assessed. Confirm receptor coverage and all equipment sources.",
            10,
            True,
        )
    text(
        36,
        539,
        "No field evidence. Noise, odour, plume re-entry and leakage require separate checks.",
        9,
    )
