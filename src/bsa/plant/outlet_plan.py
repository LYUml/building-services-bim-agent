"""Supply coverage maps in survey coordinates at unchanged fan speed."""

import math

import shapely as sh

from . import room_outlets, room_trees
from .sheet_template import Page


def limits(study):
    return study["brief"].get("supply_outlets", {}).get("plan_limits")


def changes(prior, issued, released):
    """Compare assigned room areas, even when the set of supplies changes."""
    old, new = (p.get("room_layout") for p in (prior, issued))
    if not old and not new:
        return None
    if not old or not new or limits(old) != limits(new):
        raise ValueError("Different supply coverage basis")
    rule = limits(new)
    if not rule:
        return None
    if old["issued"].keys() != new["issued"].keys():
        raise ValueError("Different rooms in supply coverage comparison")
    rooms = {}
    for key in sorted(new["issued"]):
        a, b = (p["issued"][key]["outlets"] for p in (old, new))
        if key not in released and a == b:
            continue
        areas = [
            math.fsum(r["assigned_m2"] for r in group.values()) for group in (a, b)
        ]
        if not min(areas) > 0 or not abs(areas[0] - areas[1]) <= 1e-6:
            raise ValueError("Changed supply assignment area in " + key)
        before, after = room_outlets.coverage(a), room_outlets.coverage(b)
        states = {}
        for phase, x in before.items():
            y = after[phase]
            if not all(rule["min_coverage"] - 1e-8 <= v <= 1 + 1e-8 for v in (x, y)):
                raise ValueError("Check supply coverage in " + key)
            states[phase] = dict(
                before=x,
                after=y,
                delta_pp=100 * (y - x),
                before_gap_m2=areas[0] * max(0.0, 1 - x),
                after_gap_m2=areas[1] * max(0.0, 1 - y),
                declined=y < x - 1e-8,
            )
        rooms[key] = dict(before=sorted(a), after=sorted(b), states=states)
    return dict(
        field_verified=False,
        minimum=rule["min_coverage"],
        rooms=rooms,
        declined_rooms=[
            k
            for k, v in rooms.items()
            if any(r["declined"] for r in v["states"].values())
        ],
    )


def change_rows(book, plan, data):
    rows = []
    for key, room in sorted(data["rooms"].items()):
        for phase, label in (
            ("clean", "Normal"),
            ("unchanged_speed", "Pre-reset"),
            ("reset", "Reset"),
        ):
            r = room["states"][phase]
            rows.append(
                [
                    plan["room_numbers"][key],
                    label,
                    f"{r['before']:.1%}",
                    f"{r['after']:.1%}",
                    f"{r['delta_pp']:+.2f}" if round(r["delta_pp"], 2) else "0.00",
                    f"{r['before_gap_m2']:.3f}",
                    f"{r['after_gap_m2']:.3f}",
                    "Review" if r["declined"] else "-",
                ]
            )
    book.rows(
        "Change in supply coverage",
        f"Isothermal throw. Minimum {data['minimum']:.1%}. Review each decrease. Pre-reset uses the loaded filter at the original speed. See M-800 series.",
        [42, 128, 232, 324, 409, 501, 605, 721],
        [
            "Room",
            "Duty",
            "Prior",
            "Issued",
            "Change pp",
            "Prior gap m2",
            "Issued gap m2",
            "Check",
        ],
        rows,
    )


def line(plan, key):
    ends = plan["room_layout"]["issued"][key]["outlets"]
    area = math.fsum(r["assigned_m2"] for r in ends.values())
    fractions = room_outlets.coverage(ends)
    low = fractions["unchanged_speed"]
    return [
        plan["room_numbers"][key],
        next(iter(sorted(ends))),
        str(len(ends)),
        f"{area:.2f}",
        f"{min(r['wall_m'] for r in ends.values()):.3f}",
        f"{fractions['clean']:.1%}",
        f"{low:.1%}",
        f"{max(0.0, 1 - low) * area:.3f}",
    ]


HEAD = ["Room", "First", "Qty", "Area m2", "Wall m", "Normal", "Pre-reset", "Gap m2"]


def report(book, plan):
    study = plan["room_layout"]
    rule = limits(study)
    if not rule:
        return
    book.rows(
        "Assigned plan area under filter loading",
        f"Project minimum {rule['min_coverage']:.1%}. Supply centres at least {rule['min_wall_m']:.3f} m from walls. Count each part of the room once.",
        [42, 140, 228, 290, 393, 485, 583, 688],
        HEAD,
        [line(plan, key) for key in sorted(study["issued"])],
    )
    book.rows(
        "Limits of the plan check",
        "See the shaded areas on the M-800 series and check changes at clean fan speed.",
        [42, 213],
        ["Term", "Basis"],
        [
            [
                "Normal",
                "Coverage at scheduled flow. The control restores that flow after a filter change in resistance.",
            ],
            [
                "Pre-reset",
                "Loaded filter at the original speed. Gap is the area outside the assigned isothermal throw.",
            ],
            [
                "Coverage",
                "The nearest outlet must serve each point. Overlapping throw from another cell receives no credit.",
            ],
            [
                "Wall",
                "Shortest distance from a supply centre to the room boundary. Confirm actual finishes and discharge pattern.",
            ],
            [
                "Occupants",
                "Check mixing, draught, wall attachment, return locations and temperature effects separately.",
            ],
        ],
    )


def shade(page, gap):
    from .routed_sheets import envelope

    if gap.is_empty or gap.area < 1e-7:
        return
    envelope(page, gap, "H-GAP")
    # Clip the hatch in model coordinates. Keep paper spacing constant.
    a, b, c, d = gap.bounds
    step = page.scale * 0.0035
    for n in range(math.floor((a + b) / step), math.ceil((c + d) / step) + 1):
        y = n * step
        chord = sh.LineString([(a, y - a), (c, y - c)])
        for r in sh.get_parts(chord.intersection(gap)):
            if r.geom_type == "LineString" and r.length > 0.0005 * page.scale:
                page.line(
                    *page.world(*r.coords[0]), *page.world(*r.coords[-1]), "H-HATCH"
                )


def room(page, plan, key, outline):
    from .routed_sheets import envelope

    envelope(page, outline, "A-WALL")
    ends = plan["room_layout"]["issued"][key]["outlets"]
    locations = [plan["nodes"][tag]["xyz"][:2] for tag in sorted(ends)]
    for tag, point, cell in zip(
        sorted(ends), locations, room_trees.cells(outline, locations), strict=True
    ):
        r = ends[tag]["states"]["unchanged_speed"]
        inside = sh.Point(point).buffer(r["t50_m"], quad_segs=128)
        if abs(r["covered_m2"] - cell.intersection(inside).area) > 1e-4 * cell.area:
            raise ValueError("Check pre-reset coverage at " + tag)
        envelope(page, cell, "H-ZONE")
        shade(page, cell.difference(inside))
        x, y = page.world(*point)
        page.line(x - 2, y, x + 2, y, "H-SUPPLY")
        page.line(x, y - 2, x, y + 2, "H-SUPPLY")
        page.text(x - 1.45 * len(tag), y + 3.5, tag, 3.25, True)


def drawings(plan, cover):
    study = plan.get("room_layout")
    if not study or not (rule := limits(study)):
        return
    index = 801 + math.ceil(len(plan.get("ceiling_reserves", {})) / 24)
    header = dict(
        cover,
        building="Supply coverage",
        plan_units="Plan in mm    /    Areas in m2",
        credit="Review near-wall jets and occupied zone measurements. Isothermal coverage alone cannot verify comfort.",
        plan_note="Diagonal hatching marks gaps at the unchanged speed. Each outlet serves only its own cell. See M-700 schedules.",
    )
    for i, level in enumerate(plan["levels"]):
        outlines = {
            r["key"]: sh.Polygon(r["ring"])
            for r in level["boundaries"]
            if r["key"] in study["issued"]
        }
        keys = sorted(outlines)
        for start in range(0, len(keys), 14):
            batch = keys[start : start + 14]
            if index > 899:
                raise ValueError("Split the area schedules by building")
            name = f"M-{index}"
            index += 1
            x, y, u, v = sh.total_bounds([outlines[k] for k in batch])
            scale = next(
                (
                    s
                    for s in (
                        10,
                        15,
                        20,
                        25,
                        40,
                        50,
                        75,
                        100,
                        125,
                        150,
                        200,
                        250,
                        300,
                        400,
                        500,
                    )
                    if (u - x) * 1000 / s <= 420 and (v - y) * 1000 / s <= 409
                ),
                None,
            )
            if not scale:
                raise ValueError("Split the outlet coverage plan by area")
            caption = (
                "Supply coverage    /    " + plan["storey_names"][plan["storeys"][i]]
            )
            page = Page(
                header,
                name,
                caption,
                scale,
                [500 * (x + u) - 238 * scale, 500 * (y + v) - 283 * scale],
            )
            for code, color, weight in [
                ("H-GAP", 1, 35),
                ("H-HATCH", 1, 20),
                ("H-ZONE", 8, 13),
            ]:
                page.doc["layers"][code] = dict(color=color, lineweight=weight)
            page.text(
                14,
                538,
                "ISOTHERMAL THROW    /    Local supplies at clean fan speed with increased filter resistance    /    Hatching shows the assigned area beyond T50",
                3.45,
                True,
            )
            page.line(466, 65, 466, 517)
            page.text(480, 506, "ASSIGNED AREA    /    Radial supply", 4.6, True)
            page.text(
                480,
                492,
                f"Minimum coverage {rule['min_coverage']:.1%}    /    Minimum centre to wall {rule['min_wall_m']:.3f} m",
                3.6,
            )
            page.table(
                480,
                467,
                340,
                [0, 54, 96, 123, 166, 206, 249, 299],
                HEAD,
                [line(plan, k) for k in batch],
                17,
            )
            for j, note in enumerate(
                [
                    "First identifies the first supply mark in the room. See the M-700 series for all outlets.",
                    "Normal gives the clean or reset duty. Pre-reset gives the loaded filter at the clean speed.",
                    "Wall is the shortest supply centre setback. Gap is the uncovered area before reset.",
                    "No credit for throw beyond a cell edge. Verify temperature effects and return paths.",
                ]
            ):
                page.text(480, 147 - j * 17, note, 3.6)
            for key in batch:
                room(page, plan, key, outlines[key])
            yield name, page.doc
