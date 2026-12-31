"""Editable air schematics and commissioning targets for audited shared-air paths."""

from functools import partial

from .sheet_template import Page
from .bank_field import summary

WIDTH = 7


def panels(live):
    for bank in live["banks"]:
        count = len(bank["performance"]["sides"]["S"]["paths"])
        for start in range(0, count, WIDTH):
            yield "AH" + bank["tag"], start, count


def sheets(live):
    parts = list(panels(live))
    return {
        f"M-{201 + i // 2}": partial(plate, index=i) for i in range(0, len(parts), 2)
    }


def arrow(page, x, y, dx, dy, layer):
    # Open arrow to preserve the direction on monochrome plots.
    for sign in (-1, 1):
        page.line(
            x, y, x - 4 * dx + sign * 1.7 * dy, y - 4 * dy - sign * 1.7 * dx, layer
        )


def branch(page, rooms, marks, side, x, cy, row):
    k, m = marks
    tag = rooms[m["zone"]]["number"]
    ink = "H-SUPPLY" if side == "S" else "H-EXTRACT"
    d = 1 if side == "S" else -1
    rail = cy + 66 * d
    page.line(x, rail, x, cy + 31 * d, ink)
    arrow(page, x, cy + 41 * d, 0, -1, ink)
    page.poly(
        [
            (x - 38, cy + 31 * d),
            (x + 38, cy + 31 * d),
            (x + 38, cy + 3 * d),
            (x - 38, cy + 3 * d),
        ],
        "H-UNIT",
    )
    head = cy + (21 if d == 1 else -13)
    page.text(x - 34, head, k, 4, True)
    label = "Rm " + tag
    if len(label) > 16:
        label = m["zone"]
    page.text(x - 4, head, label, 3.5)
    page.text(
        x - 34, head - 10, "D%.1f    %.1f L/s" % (m["branch_mm"], m["target_lps"]), 3.6
    )
    page.text(
        x - 36,
        rail + (6 if d == 1 else -10),
        "%s    D%.0f    %.1f" % (m["main"], m["main_mm"], m["main_lps"]),
        3.5,
        True,
    )
    page.text(x + 6, cy + (47 if d == 1 else -53), "%.1f Pa" % m["balance_pa"], 3.3)
    if k == row["index_mark"]:
        page.text(x - 35, cy + (36 if d == 1 else -42), "INDEX", 3.3, True)
    for i, tag in enumerate(m["heaters"]):
        page.text(x - 36, cy + (49 if d == 1 else -54) + 7 * i, tag, 3.2, True)
        page.poly(
            [
                (x - 3, cy + 51 * d),
                (x + 3, cy + 51 * d),
                (x + 3, cy + 57 * d),
                (x - 3, cy + 57 * d),
            ],
            "H-UNIT",
        )


def panel(page, plan, part, cy, exposure=None):
    ah, start, count = part
    unit = plan["units"][ah]
    sides = unit["sides"]
    end = min(start + WIDTH, count)
    page.text(16, cy + 95, ah, 6, True)
    page.text(67, cy + 95, f"Branches   {start + 1} - {end}   /   {count}", 4)
    page.text(
        199,
        cy + 95,
        "Supply and return    %.1f L/s" % sides["S"]["target_lps"],
        4.3,
        True,
    )
    page.text(
        402, cy + 95, "Outside    %.1f L/s" % sides["S"]["weather"]["target_lps"], 4.2
    )
    recirc = sides["S"]["target_lps"] - sides["S"]["weather"]["target_lps"]
    page.text(548, cy + 95, "Recirculated    %.1f L/s" % max(0, recirc), 4.2)
    loaded = "loaded_pa" in sides["S"]
    page.text(
        687,
        cy + 95,
        "Fan Pa    /    Clean, loaded, available"
        if loaded
        else "Fan pressure    /    Required, available",
        3.6,
    )
    page.poly([(74, cy - 77), (159, cy - 77), (159, cy + 77), (74, cy + 77)], "H-UNIT")
    page.text(89, cy - 2, ah, 5.7, True)
    page.line(74, cy - 12, 159, cy - 12)
    page.line(74, cy + 12, 159, cy + 12)
    for code in "SE":
        d = 1 if code == "S" else -1
        ink = "H-SUPPLY" if code == "S" else "H-EXTRACT"
        row = sides[code]
        weather = row["weather"]
        y = cy + 66 * d
        page.line(15, y, 74, y, ink)
        arrow(page, 65 if d == 1 else 23, y, d, 0, ink)
        page.text(16, y + 6, weather["mark"], 4, True)
        page.text(16, y - 12, "D%.0f" % weather["diameter_mm"], 3.7)
        page.text(16, y - 22, "%.1f L/s" % weather["target_lps"], 3.7)
        if exposure:
            duct = exposure["openings"][weather["mark"]]
            page.text(16, y - 29, "Duct %.2f m/s" % duct["duct_ms"], 3.5)
        page.text(
            84,
            cy + (43 if d == 1 else -32),
            "SUPPLY" if d == 1 else "RETURN",
            4.1,
            True,
        )
        page.text(
            84,
            cy + (30 if d == 1 else -45),
            "%.1f / %.1f / %.1f"
            % (row["required_pa"], row["loaded_pa"], row["available_pa"])
            if loaded
            else "%.1f / %.1f Pa" % (row["required_pa"], row["available_pa"]),
            3.8,
        )
        entries = list(row["terminals"].items())[start:end]
        if len(row["terminals"]) != count:
            raise ValueError("Supply and return branch inventory differs at " + ah)
        xs = [228 + 91 * i for i in range(len(entries))]
        if start:
            page.line(159, y, 174, y, ink)
            page.line(183, y, xs[-1], y, ink)
            for x in (174, 183):
                page.line(x - 2, y - 3, x + 2, y + 3, ink)
        else:
            page.line(159, y, xs[-1], y, ink)
        if end < count:
            page.line(xs[-1], y, 824, y, ink)
            page.text(790, y + 5, "CONT.", 3.2)
        for x, mark in zip(xs, entries, strict=True):
            arrow(page, x - 29, y, d, 0, ink)
            branch(page, plan["rooms"], mark, code, x, cy, row)


def plate(m, level, live, *, index):
    plan = live["measurement_plan"]
    name = f"M-{201 + index // 2}"
    label = m["building"] + "    /    " + m["ifc_scope"]["storey"]
    page = Page(
        dict(
            m,
            label=label,
            units="D in mm    /    Air in L/s    /    Losses in Pa",
            note="Design targets only. Verify fan settings, damper curves, available pressure and field readings before acceptance.",
        ),
        name,
        "Air distribution    /    System schematic",
        1,
        (0, 0),
        register=True,
    )
    page.text(
        14,
        539,
        "Main label    /    Mark, diameter (mm), flow (L/s)       |       Branch pressure    /    Required balancing loss       |       INDEX    /    Governing path",
        3.6,
    )
    for i, part in enumerate(list(panels(live))[index : index + 2]):
        panel(page, plan, part, 422 - i * 222, live.get("weather_review"))
    page.line(6, 311, 830, 311)
    page.line(6, 102, 830, 102)
    # Keep the two or three rows inside the band above the title at y=49.
    weather = "weather_review" in live
    heading, instruction = (87, 73) if weather else (84, 64)
    page.text(16, heading, "Field checks", 5, True)
    page.text(
        111,
        heading,
        "Read each terminal and both fan streams at a stable duty. Measure intake and relief independently. Verify the mixed air fraction.",
        3.8,
    )
    page.text(
        16,
        instruction,
        "Use the native marks and measurement plan for test locations. Confirm each pressure basis with the fan supplier. Room codes correspond to M-101.",
        3.8,
    )
    if weather:
        page.text(
            16,
            59,
            "Duct speeds use the round connections. Confirm grille free areas, wind and exhaust re-entry separately. See the station weather review.",
            3.8,
        )
    return page.doc


def pages(plan, page, text, row, checks):
    counts = summary(plan)
    systems = list(plan["units"].items())
    for i in range(0, len(systems), 10):
        page(
            "Air balance and measurement plan",
            "Design targets from the reopened network. Obtain site readings separately. Match each station to its native mark and UID in air-test.json.",
        )
        headline = "{terminals} terminals    /    {zones} rooms    /    {points} traverse readings per sample".format(
            **counts
        )
        text(36, 132, headline, 14, True)
        checks.append(headline)
        cols = (36, 111, 197, 269, 354, 455, 565, 680)
        row(
            168,
            cols,
            [
                "Unit",
                "Fan L/s",
                "OA L/s",
                "Relief L/s",
                "S index",
                "R index",
                "Required S/R Pa",
                "Available S/R Pa",
            ],
            True,
        )
        for j, (ah, u) in enumerate(systems[i : i + 10]):
            s, r = u["sides"]["S"], u["sides"]["E"]
            row(
                192 + j * 20,
                cols,
                [
                    ah,
                    "%.1f" % s["target_lps"],
                    "%.1f" % s["weather"]["target_lps"],
                    "%.1f" % r["weather"]["target_lps"],
                    s["index_mark"],
                    r["index_mark"],
                    "%.1f / %.1f" % (s["required_pa"], r["required_pa"]),
                    "%.1f / %.1f" % (s["available_pa"], r["available_pa"]),
                ],
            )
        text(36, 399, "Field readings pending", 12, True)
        for j, line in enumerate(
            [
                "Check each supply and return with a suitable calibrated hood. Confirm fan and weather airflows independently at stable cooling duty.",
                "Measure static pressure on the stated fan basis. Inspect damper curves and system losses before changing settings. Recheck the full system.",
                "For each room record control temperature, local dry bulb and speed at four indoor positions and 0.1, 0.6 and 1.1 m above the floor.",
                "Use synchronized samples. Check each branch against its design duty and the outdoor fraction against room ventilation requirements.",
                "The cooling traverse is a project screen. Confirm accessibility, calibration, sample timing and the effects of leakage and mixing on site.",
                "Rooms with incomplete sampling geometry    /    %d. Resolve these in the field before sign-off."
                % len(counts["incomplete"]),
            ]
        ):
            text(36, 422 + j * 22, line, 9)
