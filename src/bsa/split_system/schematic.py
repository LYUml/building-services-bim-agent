"""Native diagram sheets for verified room air, DX lines and condensate."""

from math import ceil

from bsa.plant.bank_schematic import arrow
from bsa.plant.sheet_template import Page
from bsa.roomair.sheet import source_note

from .air_paths import register


TITLE = "Connected room systems"
SUPPLY = "H-SUPPLY"
RETURN = "H-EXTRACT"


def assign(rows):
    count = ceil(len(rows) / 6)
    if not 1 <= count <= 99:
        raise ValueError("Check split schematic sheet count")
    first = {}
    pages = {}
    for i in range(count):
        name = f"M-{201 + i}"
        group = rows[round(len(rows) * i / count) : round(len(rows) * (i + 1) / count)]
        for row in group:
            row["schematic"] = name
            row["lead"] = first.setdefault(row["zone"], name)
        pages[name] = group
    return pages


def box(p, x, y, w, h):
    p.poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], "H-UNIT")


def route(p, x, u, y, forward, layer):
    p.line(x, y, u, y, layer)
    arrow(p, u - 6 if forward else x + 6, y, 1 if forward else -1, 0, layer)


def duct(a):
    return f"{'/'.join(a['marks'])}    D{a['diameter_mm']:g}"


def circuit(p, q, y):
    a = q["air"]
    p.text(16, y + 18, q["zone"], 5.5, True)
    p.text(16, y + 7, "Room  " + str(q["room"]), 3.7)
    p.text(16, y - 5, f"{q['key']}    /    {q['position']} of {q['count']}", 3.9, True)
    p.text(16, y - 18, q["plan"] + "    /    " + q["section"], 3.55)
    for sign, layer, terminal, segment in [
        (1, RETURN, a["path"][0], "entering"),
        (-1, SUPPLY, a["path"][-1], "leaving"),
    ]:
        cy = y + sign * 12
        box(p, 99, cy - 7, 38, 14)
        p.text(105, cy - 1.7, terminal, 4.2, True)
        route(p, 137, 220, cy, sign == 1, layer)
        p.text(149, cy + 4, duct(a[segment]), 3.55)
    p.text(146, y - 1, f"{a['lps']:.2f} L/s each way", 3.55, True)
    box(p, 220, y - 17, 66, 34)
    p.text(228, y + 5, a["fan"], 5.1, True)
    p.text(228, y - 7, "Indoor", 3.7)
    p.text(220, y + 22, q["unit_type"], 3.8, True)
    lines = q["pipes"]
    box(p, 387, y - 17, 47, 34)
    p.text(393, y + 5, lines["L"]["end"], 5.1, True)
    p.text(393, y - 7, "Outdoor", 3.7)
    for kind, dy in (("L", 9), ("G", -9)):
        pipe = lines[kind]
        p.line(286, y + dy, 387, y + dy, "P-PAIR")
        p.text(
            293,
            y + dy + 4,
            f"{pipe['pipe']}    OD {pipe['od_mm']:g}    {pipe['length_m']:.3f} m",
            3.45,
        )
    pipe = lines["C"]
    p.line(254, y - 17, 254, y - 28, "P-DRAIN")
    route(p, 254, 390, y - 28, True, "P-DRAIN")
    p.text(
        262,
        y - 25,
        f"{pipe['pipe']}   DN{pipe['dn']:g}   {q['slope']:.2%}   fall {q['fall_mm']:.1f} mm",
        3.55,
    )
    p.text(394, y - 29, pipe["end"] + "   air break", 3.45, True)
    p.text(456, y + 16, f"Fan    {q['fan_pa']:.1f} Pa", 4, True)
    p.text(456, y + 5, f"Trim    {q['trim_pa']:.2f} Pa", 3.8)
    p.text(456, y - 6, f"Loaded    {q['dirty_lps']:.1f} L/s", 3.8)
    p.text(456, y - 19, f"Room total    {q['total_lps']:.1f} L/s", 3.7, True)


def weather(p, zone, y):
    if not zone["ventilation"]:
        p.text(
            574,
            y + 6,
            zone["zone"]
            + "    /    "
            + (
                "Shared outdoor air for the room"
                if zone.get("transfers")
                else "One outdoor pair for the room"
                if zone["lead_has_air"]
                else "Outdoor air outside this circuit"
            ),
            4.4,
            True,
        )
        if zone["lead_has_air"]:
            note = f"See {zone['lead']}    /    First circuit in this room. Count the outdoor duty once."
        else:
            note = "Confirm the separate outdoor air provision and exhaust routes."
        p.text(574, y - 8, note, 3.7)
        return
    transfers = [v for v in zone["ventilation"].values() if "transfer" in v]
    if transfers:
        p.text(
            575,
            y - 2,
            f"WC transfer    {sum(v['lps'] for v in transfers):.2f} L/s    /    See M-301 onwards",
            3.6,
            True,
        )
    for kind, dy, ink in (("S", 15, SUPPLY), ("X", -15, RETURN)):
        v = zone["ventilation"][kind]
        inlet = kind == "S"
        path = v["path"] if inlet else v["path"][::-1]
        cy = y + dy
        for x, mark in [(571, path[0]), (670, v["fan"]), (776, path[-1])]:
            box(p, x, cy - 7, 43, 14)
            p.text(x + 5, cy - 2, mark, 3.95, True)
        route(p, 614, 670, cy, inlet, ink)
        route(p, 713, 776, cy, inlet, ink)
        p.text(
            621,
            cy + 4,
            f"D{v['entering' if inlet else 'leaving']['diameter_mm']:g}",
            3.5,
        )
        p.text(721, cy + 4, f"{v['lps']:.2f} L/s", 3.65, True)
        p.text(621, cy - 9, f"{v['clean_pa']:g} / {v['loaded_pa']:g} Pa", 3.35)
        p.text(
            721,
            cy - 9,
            f"D{v['leaving' if inlet else 'entering']['diameter_mm']:g}",
            3.45,
        )


def draw(m, tag, rows, ventilated):
    source, credit = source_note(m, True)
    p = Page(
        dict(
            m,
            source=source,
            credit=credit,
            label=m["building"],
            units="Air in L/s    /    D, OD and DN in mm    /    NTS",
            note="Commission airflow and controls on site. Confirm supports, weather protection, fire stopping and downstream drainage.",
        ),
        tag,
        "Room air and split services    /    System schematic",
        1,
        (0, 0),
        register=True,
    )
    p.doc["layers"].update(
        {
            "P-PAIR": dict(color=5, lineweight=35),
            "P-DRAIN": dict(color=3, lineweight=35),
        }
    )
    p.text(
        14,
        539,
        "Arrows show design airflow and gravity drainage. L and G are the reversible refrigerant pair. Each T is a proposed air break.",
        3.85,
    )
    for x, title in (
        (16, "01   Zone"),
        (99, "02   Return and supply"),
        (293, "03   Liquid, gas and drain"),
        (456, "04   Air balance"),
        (571, "05   Outdoor air and exhaust"),
    ):
        p.text(x, 517, title, 4.6, True)
    for x in (87, 446, 559):
        p.line(x, 81, x, 534)
    p.line(6, 506, 830, 506)
    pitch = min(130, 425 / len(rows))
    for i, q in enumerate(rows):
        y = 506 - pitch * (i + 0.5) + 2
        circuit(p, q, y)
        weather(
            p,
            dict(q, lead_has_air=q["zone"] in ventilated, transfers="sanitary" in m),
            y,
        )
        p.line(6, 506 - pitch * (i + 1), 830, 506 - pitch * (i + 1))
    p.text(
        15,
        68,
        "Return R to indoor U to supply S.    Room total sums recirculation across all indoor units.    Trim is the design balancing loss.",
        3.8,
        True,
    )
    p.text(
        15,
        56,
        "Outdoor intake and discharge on the left of each fan.    Room grilles on the right.    Pressures are clean / loaded.    See M-301 onwards for setting out."
        if ventilated
        else "Only recirculation is traced here. Check outdoor air, transfer and exhaust separately.",
        3.7,
    )
    return p.doc


def sheets(m, plotted, service, receipt, annual):
    rows = register(m, plotted, service, receipt, annual)
    parts = assign(rows)
    ventilated = {q["zone"] for q in rows if q["ventilation"]}
    return {tag: draw(m, tag, part, ventilated) for tag, part in parts.items()}, rows


def index(rows):
    return {r["key"]: r["schematic"] for r in rows}


def fields(r):
    path = r["air"]
    liquid, gas, drain = [r["pipes"][k] for k in "LGC"]
    vent = r["ventilation"]
    return [
        r["schematic"],
        r["zone"],
        r["key"],
        " / ".join((path["path"][0], path["fan"], path["path"][-1])),
        f"{path['lps']:.2f}",
        f"{vent['S']['lps']:.2f}" if vent else "-",
        f"{vent['X']['lps']:.2f}" if vent else "-",
        " / ".join([liquid["pipe"], gas["pipe"], liquid["end"]]),
        drain["pipe"] + " / " + drain["end"],
        r["section"],
    ]


def pages(rows, page, row, txt, ink, rust):
    for i in range(0, len(rows), 12):
        page(
            TITLE,
            "Follow the native marks from return to supply. Each row represents one indoor unit. Air volumes are design values in L/s.",
        )
        x = [40, 99, 151, 208, 340, 397, 453, 512, 646, 738]
        row(
            130,
            x,
            [
                "Diagram",
                "Zone",
                "Circuit",
                "Return / unit / supply",
                "Loop",
                "Fresh",
                "Extract",
                "Liquid / gas / outdoor",
                "Drain / end",
                "Section",
            ],
            True,
        )
        for j, q in enumerate(rows[i : i + 12]):
            row(154 + 22 * j, x, fields(q))
        txt(
            37,
            433,
            "The loop recirculates air in one room. Read the separate outdoor supply and extract once per zone, even when several units share the room.",
            10,
            ink,
            True,
        )
        txt(
            37,
            455,
            "Extract gives the direct duty only. Add the WC transfer on the sanitary schedule for each donor. A dash indicates a shared duty."
            if any(len(q["ventilation"]) > 2 for q in rows)
            else "A dash indicates a shared duty shown on the first row or a separate ventilation scope. Check operating periods and the ventilation schedule.",
            10,
        )
        txt(
            37,
            477,
            "Liquid and gas flow can reverse. Each drain leads to a proposed air break. Confirm the downstream connection, capacity and protection.",
            10,
        )
        txt(
            37,
            505,
            "Reopened connectors and displayed flow values describe the issued model. Test actual flow, sound, controls and drainage on site.",
            10,
            rust,
            True,
        )


def verify_report(text, rows):
    body = " ".join(text.split())
    if body.count(TITLE) != ceil(len(rows) / 12) or any(
        body.count(" ".join(fields(r))) != 1 for r in rows
    ):
        raise ValueError("Connected system register differs from report")


def replay(root, info, m, plotted, service, receipt, annual, content):
    from bsa import drawing_document
    from bsa.plant import bank_sheet
    from bsa.plant.issue import digest
    from .revision import read, load

    found = [e["sheet"] for e in info["sheets"] if e["sheet"].startswith("M-2")]
    if not found and "system_schematics" not in info and TITLE not in content:
        return  # Prior split issues did not include the register.
    expected, rows = sheets(m, plotted, service, receipt, annual)
    if sorted(found) != sorted(expected) or info.get("system_schematics") != index(
        rows
    ):
        raise ValueError("Missing or unexpected split schematic")
    verify_report(content, rows)
    for key, doc in expected.items():
        path = load(root, key + ".json")
        dwg = load(root, key + "/Drawing.dwg")
        if (
            read(path) != doc
            or digest(dwg) != info["sha256"][key]
            or not drawing_document.verify(path, dwg.parent)["native_reopen_pass"]
        ):
            raise ValueError("Changed split schematic " + key)
        bank_sheet.verify(doc, load(root, key + "/reopened/source-export.dxf"))
