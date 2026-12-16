"""Paginated occupied comfort transitions for control trials and sealed revisions."""

from datetime import date, timedelta

TITLES = ("Occupied hours across control trials", "Occupied hours across the revision")
LABELS = {
    "base": "Primary",
    "near_rating": "Rating",
    "ground": "Slab",
    "partition": "Wall",
}
ROWS = 15


def pairs(data):
    if "attempts" in data:
        for i, trial in enumerate(data["attempts"]):
            if "hourly" not in trial:
                continue
            tag = next(
                (
                    v
                    for k, v in (
                        ("fan_pa", "Fan"),
                        ("preheat", "Start"),
                        ("radiant", "Water"),
                    )
                    if k in trial
                ),
                "Heat",
            )
            changes = trial["hourly"]
            yield f"{tag} {changes['reference']} to {i}", changes
    elif "comfort_changes" in data:
        yield "Revision", data["comfort_changes"]


def stamp(series, side):
    stamps = [h for pair, times in series.items() if pair[side] == "P" for h in times]
    if not stamps:
        return "-"
    day, hour = divmod(min(stamps) - 1, 24)
    dt = date(2025, 1, 1) + timedelta(days=day)
    return f"{dt.month:02d}-{dt.day:02d} {hour + 1:02d}"


def lines(data):
    for label, change in pairs(data):
        if change["different"]:
            yield [label, "Basis", "differs", *(["-"] * 9)]
            continue
        for m in change["unavailable"]:
            yield [label, LABELS[m], "Missing", *(["-"] * 9)]
        for m, zones in change["cases"].items():
            any_change = False
            for k, zone in sorted(zones.items()):
                for t in ("comfort", "sensitivity"):
                    q = zone[t]
                    moves = q["transitions"]
                    if not moves:
                        continue
                    any_change = True
                    yield [
                        label,
                        LABELS[m],
                        k,
                        f"{q['vr_ms']:g}",
                        str(q["before_h"]),
                        str(q["after_h"]),
                        str(q["gained_h"]),
                        str(q["lost_h"]),
                        str(len(moves.get("PC", []))),
                        str(len(moves.get("PW", []))),
                        stamp(moves, 0),
                        stamp(moves, 1),
                    ]
            if not any_change:
                yield [label, LABELS[m], "Stable", *(["-"] * 9)]


def pages(data, page, row, txt, ink, rust):
    items = list(lines(data))
    revision = "attempts" not in data
    for start in range(0, len(items), ROWS):
        page(
            TITLES[revision],
            "Reopened issues. Before and after count passing occupied hours at each relative air speed."
            if revision
            else "Control attempt numbers in plan.json. A water trial uses its own matched air reference and remains a study only.",
        )
        positions = [40, 133, 193, 252, 301, 355, 406, 456, 502, 548, 603, 704]
        row(
            124,
            positions,
            [
                "Pair",
                "Case",
                "Room",
                "m/s",
                "Before",
                "After",
                "Gain",
                "Lost",
                "Cold",
                "Warm",
                "First loss",
                "First gain",
            ],
            True,
        )
        for n, fields in enumerate(items[start : start + ROWS]):
            row(148 + 19 * n, positions, fields)
        for n, line in enumerate(
            (
                "Dates give month, day and hour ending in local standard time. Stable means every occupied classification in the case stayed the same.",
                "Cold and warm split newly lost hours by PMV sign. Any other lost hours lack a valid result. Missing samples remain in the denominator.",
                "Only changed classifications are listed by room. A gain may offset a loss in the annual count. Check the full time series before attribution.",
                "Review retained rooms with losses. The slab and wall cases show separate envelope assumptions."
                if revision
                else "Review lost hours outside the proposed work before changing controls. Confirm air speed, room conditions and equipment operation on site.",
            )
        ):
            txt(38, 451 + n * 23, line, 10, rust if n == 3 else ink, n == 3)


def verify(text, data):
    body = " ".join(text.split())
    items = list(lines(data))
    title = TITLES["attempts" not in data]
    if body.count(title) != (len(items) + ROWS - 1) // ROWS:
        raise ValueError("Missing occupied change pages")
    for item in items:
        if body.count(" ".join(item)) != 1:
            raise ValueError("Stale occupied change row " + " ".join(item[:4]))
