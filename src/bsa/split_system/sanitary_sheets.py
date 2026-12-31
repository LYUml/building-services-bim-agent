"""Report proposed transfer cuts separately from verified duct connections."""

import textwrap
from bsa.plant.sheet_template import Page
from bsa.roomair.sheet import source_note

from . import sanitary, schematic

TITLE = "Transfer air and separate sanitary exhaust"
NOTE = "Confirm partition rights, lintels, services, fire and smoke control, privacy and noise before cutting."
SCOPE = "Proposed free areas and pressure losses. Verify flow direction and air balance in use. WC loads are outside the thermal model."
BASIS = "Use the mapped fixture count where available. Otherwise use the compartment duty. No existing door leakage credited."


def groups(vent):
    if not sanitary.balance(vent):
        return
    from . import outdoor_sheets

    values = sorted(vent["sanitary"]["pairs"].values(), key=lambda r: r["terminal"])
    start = 301 + sum(1 for _ in outdoor_sheets.groups(vent))
    for i in range(0, len(values), 4):
        tag = start + i // 4
        if tag > 399:
            raise ValueError("Insufficient drawing numbers for transfer routes")
        yield f"M-{tag}", values[i : i + 4]


def details(vent, r):
    j = r["zone"][1:]
    c = vent["circuits"]
    return c["VS" + j], c["VX" + j], c[r["terminal"]]


def fields(vent, r):
    source, direct, extract = details(vent, r)
    return [
        r["zone"],
        source["entry"]["room"],
        f"{source['read_lps']:.2f}",
        f"{direct['read_lps']:.2f}",
        r["transfer"]["duct"],
        r["room"],
        str(len(r["fixtures"])) if r["fixtures"] else "Room",
        r["terminal"],
        f"{extract['read_lps']:.2f}",
        f"{r['net_m2'] * 10000:.1f}",
        f"{r['velocity_ms']:.3f}",
        f"{r['transfer_pa']:.2f}",
    ]


def cuts(vent, subset):
    for r in subset:
        c = vent["circuits"][r["terminal"]]
        for cut in [c["entry"]["transfer"], c.get("partition")]:
            if cut:
                yield [
                    cut["probe"],
                    r["terminal"],
                    r["room"],
                    cut["wall"],
                    "Y" if cut["axis"] else "X",
                    *(f"{q * 1000:.1f}" for q in cut["centre_m"]),
                    f"{cut['opening_m'] * 1000:g}",
                    f"{cut['depth_m'] * 1000:g}",
                ]


def sheets(m, vent):
    pages = {}
    for tag, subset in groups(vent):
        source, credit = source_note(m, True)
        p = Page(
            dict(
                m,
                source=source,
                credit=credit,
                label=m["building"],
                note=NOTE,
                units="Air in L/s    /    Openings and ducts in mm",
            ),
            tag,
            TITLE,
            1,
            (0, 0),
            register=True,
        )
        p.text(
            15,
            539,
            "VS supplies outdoor air. VX discharges the remainder after all transfers from that zone. Count each VS and VX once.",
            3.85,
        )
        for x, title in (
            (16, "01   Occupied source"),
            (202, "02   Free transfer"),
            (352, "03   WC extract"),
            (533, "04   Fan"),
            (708, "05   Outside"),
        ):
            p.text(x, 512, title, 4.6, True)
        p.line(6, 501, 830, 501)
        for i, r in enumerate(subset):
            src, direct, c = details(vent, r)
            e = c["entry"]
            y = 470 - 56 * i
            for x, w, mark, note in (
                (16, 114, r["zone"], "Room  " + str(src["entry"]["room"])),
                (202, 68, e["transfer"]["probe"], f"{10000 * r['net_m2']:.1f} cm2"),
                (352, 74, e["terminal"], "Room  " + str(r["room"])),
                (533, 73, e["fan"], c["duty"]["fan"]),
                (708, 97, e["hood"], "Discharge"),
            ):
                schematic.box(p, x, y - 13, w, 26)
                p.text(x + 6, y + 3, mark, 4.45, True)
                p.text(x + 6, y - 8, note, 3.75)
            p.text(
                16,
                y + 17,
                f"{src['entry']['terminal']}    {src['read_lps']:.2f} in",
                3.75,
                True,
            )
            p.text(
                16,
                y - 22,
                f"{direct['entry']['terminal']}    {direct['read_lps']:.2f} out",
                3.75,
                True,
            )
            for x, u, label, note, ink in (
                (
                    130,
                    202,
                    f"{c['read_lps']:.2f} L/s",
                    f"{r['transfer_pa']:.1f} Pa",
                    "H-SUPPLY",
                ),
                (270, 352, f"{r['velocity_ms']:.3f} m/s", "Free area", "H-SUPPLY"),
                (
                    426,
                    533,
                    "B" + e["terminal"],
                    f"D{c['network']['ducts']['B' + e['terminal']]['mm']:g}",
                    "H-EXTRACT",
                ),
                (606, 708, "D" + e["hood"], f"{c['read_lps']:.2f} L/s", "H-EXTRACT"),
            ):
                schematic.route(p, x, u, y, True, ink)
                p.text(x + 12, y + 5, label, 3.8, True)
                p.text(x + 12, y - 10, note, 3.7)
            p.line(6, y - 26, 830, y - 26)
        p.text(16, 255, "06   Proposed internal openings", 5, True)
        p.text(
            206,
            255,
            "TG    Transfer grille    /    IP    Duct penetration    /    Axis normal to wall    /    Survey centre coordinates in mm",
            3.75,
        )
        p.table(
            15,
            228,
            803,
            [1, 72, 162, 232, 340, 407, 495, 586, 675, 750],
            [
                "MARK",
                "EXTRACT",
                "ROOM",
                "WALL",
                "AXIS",
                "X",
                "Y",
                "Z",
                "SQUARE",
                "DEPTH",
            ],
            list(cuts(vent, subset)),
            16,
        )
        p.text(
            16,
            75,
            "All transfer openings require approval. The grille loss is included in the exhaust fan duty. See M-301 onwards for the weather cuts.",
            3.9,
            True,
        )
        p.text(16, 60, SCOPE, 3.7)
        pages[tag] = p.doc
    return pages


def notes(vent):
    study = vent["sanitary"]
    return [
        "Count the intake and direct exhaust once per donor. The sum of its transfers equals intake less direct exhaust.",
        BASIS,
        "Transfer loss is part of the exhaust path. Check the free area at the proposed pressure and verify actual fan curves.",
        SCOPE,
        NOTE,
        *textwrap.wrap(study["basis"].upper() + " / " + study["source"], 114),
    ]


def pages(vent, page, row, txt, ink, rust):
    for tag, subset in groups(vent):
        page(
            TITLE + "    /    " + tag,
            "VS, VX and WX in L/s. TG shows the transfer to each WC. Count is the fixture count or one room. See drawing for cut coordinates.",
        )
        x = [40, 95, 154, 219, 278, 339, 396, 461, 530, 596, 672, 736]
        row(
            119,
            x,
            [
                "Zone",
                "From",
                "VS",
                "VX",
                "Grille",
                "WC",
                "Count",
                "Outlet",
                "WX",
                "Net cm2",
                "m/s",
                "Pa",
            ],
            True,
        )
        for i, r in enumerate(subset):
            row(144 + i * 21, x, fields(vent, r))
        txt(37, 251, "Partition openings    /    Design review required", 13, ink, True)
        for i, line in enumerate(notes(vent)):
            txt(37, 281 + i * 24, line, 10, rust if i in (3, 4) else ink, i == 4)


def verify_report(body, vent):
    for tag, subset in groups(vent):
        if TITLE + " / " + tag not in body or any(
            " ".join(x.split()) not in body for x in notes(vent)
        ):
            raise ValueError("Missing sanitary transfer limits " + tag)
        for r in subset:
            if body.count(" ".join(fields(vent, r))) != 1:
                raise ValueError("Incorrect transfer row " + r["terminal"])
