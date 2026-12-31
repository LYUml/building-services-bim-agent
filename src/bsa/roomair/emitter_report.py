"""Report the provisional emitter rating separately from simulated heat delivery."""

import re

from .case_report import RATING_CASES
from .radiant_trials import comparisons

ROWS = 14
RATING = "Water emitter at the room condition"
OUTPUT = "Water heat at operating conditions"
LIMIT = "Thermal output only. Keep the heat pump. Product duty, pressure loss, pipe routes and physical connections still require verification."


def sizing(data):
    for r in data.get("sizing", []):
        i = r["option"]
        w = data["policy"]["options"][i]["rated_w"]
        for j, point in enumerate(r["points"]):
            held = point["reason"]
            yield [
                r["zone"],
                str(i + 1),
                f"{w:g}",
                f"{point['supply_c']:g}",
                f"{point['rating_leave_c']:.2f}",
                f"{point['air_c']:g}",
                f"{point['heating_w']:.1f}",
                "-" if held else f"{point['full_flow_w']:.1f}",
                "-" if held else f"{point['residual_w']:.1f}",
                held or ("Fallback trial" if j else "Trial"),
            ]


def observations(data):
    for trial in comparisons(data):
        for mode, label in RATING_CASES:
            q = trial["results"][mode].get("output")
            if q is None:
                continue
            peak = q["peak"]
            yield [
                str(trial["index"]),
                trial["zone"],
                label,
                f"{q['hourly_peak_w']:.1f}",
                f"{q['occupied_peak_w']:.1f}",
                *(
                    [
                        f"{peak['heat_w']:.1f}",
                        str(peak["hour_ending"]),
                        "Yes" if peak["occupied"] else "No",
                        f"{peak['air_c']:.2f}",
                        f"{peak['supply_c']:.2f}",
                        f"{peak['return_c']:.2f}",
                        f"{peak['kg_s'] * 1000:.2f}",
                    ]
                    if peak
                    else ["-"] * 7
                ),
            ]


def tables(data):
    yield (
        RATING,
        list(sizing(data)),
        "Assumed hydronic options in brief order. The engine rates at 18 C entering air. The full-flow estimate uses the proposed room temperature.",
        [39, 96, 143, 206, 270, 339, 403, 479, 561, 636],
        [
            "Room",
            "Opt",
            "Rated W",
            "Water C",
            "Exit C",
            "Room C",
            "Load W",
            "Full W",
            "Gap W",
            "Screen",
        ],
        [
            "Water is the proposed supply. Exit is the calculated air outlet at the rating point. A temperature cross invalidates that setting.",
            "Full uses the crossflow model at dry reference air properties and maximum flow. A positive gap needs another source before reserve.",
            "Load is the design heating duty. No credit for this emitter is deducted from the installed air system. Check plant and product data.",
        ],
    )
    yield (
        OUTPUT,
        list(observations(data)),
        "Control trial numbers in plan.json. Thermal watts. Last seven columns describe the highest solver-step output in the full year.",
        [39, 90, 146, 212, 278, 345, 410, 477, 531, 600, 665, 737],
        [
            "Trial",
            "Room",
            "Case",
            "Hourly",
            "In use",
            "Peak",
            "Hour",
            "Occ.",
            "Air C",
            "Feed C",
            "Back C",
            "g/s",
        ],
        [
            "Hourly is the largest hourly average. In use is the maximum step output while occupied. The flag gives occupancy at the full-year peak.",
            "Hour is local hour ending from 1 January. Air is the emitter inlet. Feed and back are water temperatures at peak thermal output.",
            "The step peak adds convective and radiant rates. Water flow and temperature drop provide a separate check. Cold startup can exceed rating.",
        ],
    )


def _sheets(data):
    for title, items, subtitle, cols, headers, notes in tables(data):
        for start in range(0, len(items), ROWS):
            yield title, items[start : start + ROWS], subtitle, cols, headers, notes


def pages(data, page, row, txt, ink, rust):
    for title, lines, subtitle, cols, headers, notes in _sheets(data):
        page(title, subtitle)
        row(129, cols, headers, True)
        for i, v in enumerate(lines):
            row(154 + 19 * i, cols, v)
        for i, t in enumerate(notes):
            txt(37, 444 + i * 23, t, 10, ink)
        txt(37, 523, LIMIT, 10, rust, True)


def verify(body, data):
    """Bind rows to their own page and room, including repeated table headings."""
    parts = re.split(f"({re.escape(RATING)}|{re.escape(OUTPUT)})", " ".join(body.split()))
    sheets = list(_sheets(data))
    if parts[1::2] != [title for title, *_ in sheets]:
        raise ValueError("Missing or misordered water output page")
    for (_, lines, *_), block in zip(sheets, parts[2::2], strict=True):
        text = " " + block.strip() + " "
        cursor = 0
        for fields in lines:
            row = " " + " ".join(fields) + " "
            start = text.find(row, cursor)
            if start < 0 or text.count(row) != 1:
                raise ValueError("Stale water output row " + " ".join(fields[:3]))
            cursor = start + len(row) - 1
