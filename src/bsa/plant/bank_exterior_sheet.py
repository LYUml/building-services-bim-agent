"""Readback-based location plan and separate, coincident outdoor source schedule."""

from functools import partial

import shapely as sh
from bsa.field import spaces
from .sheet_template import Page
from .bank_space import solids


def sheets(dx):
    if "combined" not in dx:
        return {}
    return {
        f"M-{401 + i // 4}": partial(plate, index=i)
        for i in range(0, len(dx["pairs"]), 4)
    }


def groups(data, start):
    pumps = [s for s, v in data["sources"].items() if v["role"] == "heat_pump"]
    point = next(w for w in data["windows"] if w["id"] == data["critical"])
    entries = []
    for key in sorted(pumps)[start : start + 4]:
        tag = key[3:]
        for source in [key, key[1:], "OA" + tag, "EA" + tag]:
            el = data["sources"][source]
            entries.append(
                [
                    source,
                    el["role"].replace("_", " ").title(),
                    f"{el['lwa']:g}",
                    f"{point['contributions_dba'][source]:.2f}",
                    el["basis"].replace("_", " "),
                ]
            )
    return point, entries


def corners(pos, width, depth):
    x, y = pos[:2]
    return [
        (x - width / 2, y - depth / 2),
        (x + width / 2, y - depth / 2),
        (x + width / 2, y + depth / 2),
        (x - width / 2, y + depth / 2),
    ]


def plant(page, bank, pair, drain, margin):
    net = bank["network"]
    key = bank["tag"]
    ahu = net["nodes"]["AH" + key]
    unit = pair["unit"]
    w, d, h = unit["size"]
    cx, cy = page.world(*pair["xyz"][:2])
    side = 1 if net["nodes"]["OA" + key]["xyz"][0] > ahu["xyz"][0] else -1
    for mark, poly, _, _ in solids(net):
        if mark in net["nodes"]:
            if net["nodes"][mark]["kind"] not in ("AHU", "hood"):
                continue
            layer = "H-UNIT"
        else:
            if net["ducts"][mark]["system"] not in ("OA", "EA"):
                continue
            layer = "H-SUPPLY" if net["ducts"][mark]["system"] == "OA" else "H-EXTRACT"
        page.poly([page.world(*p) for p in list(poly.exterior.coords)[:-1]], layer)
    scale = 1000 / page.scale
    for prefix in ("AH", "OA", "EA"):
        mark = prefix + key
        x, y = page.world(*net["nodes"][mark]["xyz"][:2])
        if prefix == "AH":
            page.text(x - 5.6, y - 1.2, mark, 2.8, True)
        else:
            page.text(x + 5 if side > 0 else x - 18, y - 1.2, mark, 2.65, True)
    points = corners((cx, cy), w * scale, d * scale)
    page.poly(points, "H-UNIT")
    for i in (0, 1):
        page.line(*points[i], *points[i + 2], "H-UNIT")
    frame = corners((cx, cy), (w + 2 * margin) * scale, (d + 2 * margin) * scale)
    page.poly(frame, "H-CUT")
    page.text(
        cx - 7,
        cy + pair["sign"] * (d / 2 + margin / 2) * scale - 1,
        pair["outdoor"],
        2.9,
        True,
    )
    line = pair["lines"]["L"]
    a, b = [page.world(*line[k][:2]) for k in ("start", "end")]
    page.line(*a, *b, "H-SUPPLY")
    page.dim(*a, *b, -pair["sign"] * side * ((w / 2 + margin) * scale + 7))
    start, end = [page.world(*drain[k][:2]) for k in ("start", "end")]
    page.line(*start, *end, "H-EXTRACT")
    page.poly(corners(end, 1.8, 1.8), "H-UNIT")


def plate(m, level, live, *, index):
    dx = live["heat_rejection"]
    data = dx["combined"]
    point, entries = groups(data, index)
    clearance = dx["assumptions"]["clearance_m"]
    base = [o for o in spaces.parse(m)[level["id"]] if o["category"] != "area"]
    all_parts = [o["p"] for o in base]
    for bank in live["banks"]:
        all_parts.extend(p for _, p, _, _ in solids(bank["network"]))
    for pair in dx["pairs"].values():
        w, d, _ = pair["unit"]["size"]
        all_parts.append(
            sh.Polygon(corners(pair["xyz"], w + 2 * clearance, d + 2 * clearance))
        )
    x, y, u, v = sh.total_bounds(all_parts)
    scale = next(
        (
            s
            for s in (40, 50, 60, 75, 100, 125, 150)
            if (u - x) * 1000 / s <= 524 and (v - y) * 1000 / s <= 324
        ),
        None,
    )
    if scale is None:
        raise ValueError("Split outdoor plant into smaller viewports")
    page = Page(
        m,
        f"M-{401 + index // 4}",
        "01    Outdoor plant and concurrent sound sources",
        scale,
        ((x + u) * 500 - 302 * scale, (y + v) * 500 - 355 * scale),
    )
    page.text(
        14,
        538,
        "One line represents both refrigerant pipes    /    M-701 for profile and charge    /    M-502 for local drain levels    /    Equipment limits subject to confirmation",
        3.5,
    )
    page.line(597, 534, 597, 49)
    page.line(6, 178, 597, 178)
    for obj in base:
        for p in sh.get_parts(obj["p"]):
            page.poly(
                [page.world(*a) for a in list(p.exterior.coords)[:-1]],
                "A-WALL" if obj["kind"] == "WALL" else "A-OPEN",
            )
    for bank in live["banks"]:
        tag = "AH" + bank["tag"]
        plant(page, bank, dx["pairs"][tag], live["condensate"]["lines"][tag], clearance)
    x, y = page.world(*point["xyz"][:2])
    page.poly([(x - 3.2, y), (x, y + 3.2), (x + 3.2, y), (x, y - 3.2)], "H-UNIT")
    page.line(17, 485, 17, 509, "H-UNIT")
    for step in (-3, 3):
        page.line(17, 509, 17 + step, 499, "H-UNIT")
    page.text(11, 513, "+Y", 3.5, True)
    page.text(14, 159, "02    Location and service access", 5, True)
    page.text(
        14,
        143,
        f"Keep the outer rectangle clear for service    /    {clearance * 1000:g} mm beyond each heat pump    /    Open sky above",
        3.6,
    )
    page.text(
        14,
        129,
        "AH casing    /    OA outdoor intake    /    EA relief    /    OAH reversible outdoor unit    /    Diamond marks the governing receiver in plan",
        3.5,
    )
    page.text(
        14,
        115,
        "Airflow and duct sections on M-101. The two pipes share a centreline in plan. Confirm outdoor air paths and supports.",
        3.5,
    )
    page.text(
        14,
        92,
        "Verify the assumed platform, line interfaces, discharge conditions, condensate disposal and actual clearances on site.",
        3.6,
        True,
    )
    page.text(
        14,
        70,
        "Positions in survey axes. Receiver elevation can differ from this floor. Confirm source powers at the selected duty.",
        3.5,
    )
    page.text(606, 512, "03    Sound at the governing window", 5, True)
    page.text(
        606,
        494,
        f"{data['critical']}    /    X, Y, Z in m     "
        + "    ".join(f"{z:.3f}" for z in point["xyz"]),
        3.3,
    )
    page.table(
        606,
        472,
        215,
        [1, 43, 114, 151],
        ["MARK", "SOURCE", "LwA", "LpA AT WINDOW"],
        [r[:4] for r in entries],
        15,
    )
    page.text(
        606,
        208,
        "Includes separate fans and hoods on M-301"
        if "separate_exhaust" in live
        else "Simultaneous cooling at all listed sources",
        3.6,
        True,
    )
    page.text(
        606,
        193,
        f"All {len(data['sources'])} sources    /    {data['peak_dba']:.2f} dBA    /    {len(data['windows'])} windows",
        3.6,
        True,
    )
    page.text(
        606,
        176,
        f"Target {data['target_dba']:g} dBA    /    Reserve {data['reserved_db']:g} dB",
        3.5,
    )
    page.text(
        606, 160, f"Remaining margin after reserve    {data['headroom_db']:.2f} dB", 3.5
    )
    page.text(606, 137, "Values in dBA. Sum by sound energy.", 3.5)
    page.text(606, 123, "Heat pump LwA at nominal cooling.", 3.5)
    page.text(606, 109, "See report for assumptions and source basis.", 3.5)
    page.text(606, 82, "No shielding or background contribution.", 3.4)
    page.text(606, 68, "No field verification.", 3.4, True)
    return page.doc


def pages(live, page, text, row, checks):
    dx = live["heat_rejection"]
    data = dx["combined"]
    for start in range(0, len(dx["pairs"]), 4):
        point, entries = groups(data, start)
        title = "Concurrent outdoor sound"
        page(
            title,
            "All modelled outdoor sources operate together. Use separate radiated components at the assumed duty.",
        )
        checks.append(title)
        text(
            36,
            119,
            f"Window {point['id']}    /    {data['peak_dba']:.2f} dBA    /    Target {data['target_dba']:g} dBA less {data['reserved_db']:g} dB reserve    /    Margin {data['headroom_db']:.2f} dB",
            11,
            True,
        )
        cols = [40, 149, 315, 430, 583]
        row(151, cols, ["Source", "Path", "LwA dBA", "Window dBA", "Basis"], True)
        for j, fields in enumerate(entries):
            row(172 + 16 * j, cols, fields)
        text(
            36,
            443,
            f"All {len(data['sources'])} sources at {len(data['windows'])} window centres. Contributions are summed as energies over a hemisphere with no shielding.",
        )
        text(
            36,
            464,
            "Weather openings use radiated sound power at the terminal. A ducted fan rating alone cannot establish this input.",
        )
        text(
            36,
            485,
            "Limits and assumptions need supplier confirmation. Check spectral content, background, directivity and reflections on site.",
        )
        previous = live.get("revision", {}).get("previous", {})
        if "combined_peak_dba" in previous:
            text(
                36,
                507,
                f"Prior issue with the same source scope    /    {previous['combined_peak_dba']:.2f} dBA at the former governing window.",
            )
        else:
            text(
                36,
                507,
                "Inspect all per-window contributions in performance.json. The plan shows the governing location across floors.",
            )
