"""Scale model-space plans and a keyed rooftop and riser diagram on A1."""

import math
from collections import Counter


def schedule(r, i):
    """Supply and extract carry equal flows. Their bores and trim can differ."""
    ducts = r["ducts"]
    terms = sorted(k for k in r["paths"] if k.startswith("S" + str(i + 1)))
    for j, k in enumerate(terms):
        other = "E" + k[1:]
        d, e = ducts["B" + k], ducts["B" + other]
        s, t = ducts["M" + k], ducts["M" + other]
        for a, b, fmt in ((d, e, "%.0f"), (s, t, "%.0f")):
            if fmt % a["q"] != fmt % b["q"]:
                raise ValueError("Asymmetric flow in pair " + k)
        if "%.2f" % d["m"] != "%.2f" % e["m"]:
            raise ValueError("Asymmetric branch length in pair " + k)
        yield (
            104 - 14 * j,
            (
                (14, k + "   /   " + other),
                (94, "%.0f / %.0f" % (d["mm"], e["mm"])),
                (163, "%.0f" % d["q"]),
                (237, "%.0f / %.0f" % (s["mm"], t["mm"])),
                (308, "%.0f" % s["q"]),
                (393, "%.2f" % d["m"]),
                (456, "%.1f / %.1f" % (r["balance_pa"][k], r["balance_pa"][other])),
            ),
        )


def verify_export(file, sheet, r, i):
    """Read text back from the AutoCAD export of the saved DWG."""
    import ezdxf

    x0, y0 = sheet["window"][:2]
    scale = sheet["scale"]
    expected = Counter(
        (x, y, " ".join(value.split())) for y, row in schedule(r, i) for x, value in row
    )
    found = Counter()
    for entity in ezdxf.readfile(file).modelspace().query("TEXT"):
        point = entity.dxf.insert
        x, y = (point.x - x0) / scale, (point.y - y0) / scale
        if 8 < x < 538 and 52 < y < 113 and entity.dxf.layer == "H-NOTE":
            found[round(x, 2), round(y, 2), " ".join(entity.dxf.text.split())] += 1
    if not expected or expected != found:
        raise ValueError(
            "Reopened branch schedule "
            + sheet["number"]
            + " / "
            + str(list((expected - found) or (found - expected))[:3])
        )
    return len(expected)


def drawing(m, b, r, i):
    src = m["source"]
    xs, ys = zip(*m["outline"])
    L = max(xs) - min(xs)
    W = max(ys) - min(ys)
    scale = next(
        s
        for s in [25, 40, 50, 60, 75, 100, 125, 150]
        if L * 1000 / s <= 474 and W * 1000 / s <= 288
    )
    f = 1000 / scale
    layers = {
        "A-WALL": (8, 25),
        "H-SUPPLY": (5, 50),
        "H-EXTRACT": (30, 50),
        "H-EQUIP": (7, 50),
        "H-NOTE": (7, 18),
        "H-GRID": (8, 13),
        "H-DIM": (7, 18),
    }
    doc = dict(
        schema="bsa.drawing-document/1",
        source=src,
        units="mm",
        layers={k: dict(color=c, lineweight=w) for k, (c, w) in layers.items()},
        blocks={},
        entities=[],
    )

    def pt(x, y):
        return [round((x - 272) * scale, 5), round((y - 352) * scale, 5)]

    def put(kind, layer, **kw):
        doc["entities"].append(
            dict(
                id="P" + str(len(doc["entities"]) + 1),
                kind=kind,
                source=src,
                classification="given" if layer == "A-WALL" else "design_target",
                layer=layer,
                **kw,
            )
        )

    def text(x, y, s, h=3.5, bold=False):
        put(
            "text",
            "H-NOTE",
            insert=pt(x, y),
            text=s,
            height=h * scale,
            rotation=0,
            **({"emphasis": "bold"} if bold else {}),
        )

    def line(x, y, X, Y, c="H-GRID"):
        put("line", c, start=pt(x, y), end=pt(X, Y))

    def box(x, y, w, h, c="H-EQUIP"):
        put(
            "polyline",
            c,
            points=[
                pt(x + a * w / 2, y + d * h / 2)
                for a, d in ((-1, -1), (1, -1), (1, 1), (-1, 1))
            ],
            closed=True,
        )

    def xy(coord):
        return (coord[0] * f + 272, coord[1] * f + 352)

    def dim(p, q, distance):
        put(
            "dimension",
            "H-DIM",
            p1=pt(*p),
            p2=pt(*q),
            distance=scale * distance,
            text_height=3.5 * scale,
        )

    doc["sheet"] = dict(
        paper="A1",
        scale=scale,
        title="MECHANICAL    /    AIR DISTRIBUTION",
        number=f"M-{i + 1:03d}",
        typeface="sans",
        window=pt(0, 0) + pt(836, 588),
        reference_length=50 * scale,
    )
    n = m["storeys"]
    nodes = r["nodes"]
    ducts = r["ducts"]
    blue = "H-SUPPLY"
    orange = "H-EXTRACT"
    for y in (570, 532, 171, 128, 51):
        line(5, y, 831, y)
    line(542, 51, 542, 570)
    line(639, 4, 639, 51)
    text(
        338,
        576,
        "BUILDING    /    " + m["use"].upper() + "     /     " + m["building"],
        3.6,
        True,
    )
    text(663, 576, "OPEN PLAN     /     DESIGN REVIEW", 3.6, True)
    text(14, 550, f"01    Level {i + 1:02d}   /   Air distribution", 8, True)
    text(
        14,
        538,
        "Dimensions in mm    /    Circular ducts    /    Floor datum  +%.3f m    /    Duct centre  +%.3f m"
        % (i * m["height_m"] / n, (i + 1) * m["height_m"] / n - 0.78),
    )
    text(553, 551, "02    Rooftop plant", 7, True)
    text(553, 538, "Intake and discharge separated by 8.0 m on centre    /    NTS")
    put(
        "polyline",
        "A-WALL",
        points=[pt(*xy(v)) for v in m["outline"][:-1]],
        closed=True,
    )
    a, low = xy((min(xs), min(ys)))
    c, high = xy((max(xs), max(ys)))
    dim((a, low), (c, low), -17)
    dim((a, high), (a, low), -17)
    terms = []

    def detail(d):
        return "D%.0f   /   %.0f" % (d["mm"], d["q"])

    for k, d in ducts.items():
        if d["role"] not in ("main", "runout") or nodes[d["a"]]["floor"] != i:
            continue
        x, y = xy(d["start"])
        X, Y = xy(d["end"])
        thick = d["mm"] / scale
        ink = blue if d["system"] == "S" else orange
        box(
            (x + X) / 2,
            (y + Y) / 2,
            abs(X - x) if X != x else thick,
            abs(Y - y) if Y != y else thick,
            ink,
        )
    for k, t in nodes.items():
        if t["floor"] != i:
            continue
        x, y = xy(t["xyz"])
        w = t["size"][0] * f
        box(x, y, w, w)
        if t["kind"] == "terminal":
            line(x - w / 2, y - w / 2, x + w / 2, y + w / 2, "H-EQUIP")
            line(x + w / 2, y - w / 2, x - w / 2, y + w / 2, "H-EQUIP")
            if k[0] == "S":
                terms.append(k)
            sign = 1 if k[0] == "S" else -1
            y0 = y + sign * (w / 2 + 4.5)
            text(x - 5, y0 - 1.3, k, 3.7, True)
            text(x - 15, y0 + sign * 6.6 - 1.2, detail(ducts["B" + k]), 3.25)
        elif len(k) == 2:
            put(
                "circle",
                "H-SUPPLY" if k[0] == "S" else "H-EXTRACT",
                center=pt(x, y),
                radius=w * 0.32 * scale,
            )
            line(x - w * 0.21, y - w * 0.21, x + w * 0.21, y + w * 0.21, "H-EQUIP")
    # Schematic roof enclosure with service envelope and the four AHU connections.
    box(688, 452, 137, 126, "H-GRID")
    box(688, 452, 68, 68)
    for sign, col, key, label in [
        (-1, blue, "OA", "Intake"),
        (1, orange, "EA", "Relief"),
    ]:
        box(688 + sign * 93, 452, 24, 24)
        box(688 + sign * 57.5, 452, 47, 13, col)
        text(678 + sign * 93, 472, label, 3.9, True)
        text(682 + sign * 93, 451, key, 4.4, True)
        text(671 + sign * 90, 428, detail(ducts["D" + key]), 3.55)
    text(667, 458, "AHU   /   01", 5.4, True)
    text(666, 446, "%.0f m3/h" % r["plant"]["q"], 4.2)
    text(666, 433, "Heat recovery", 3.65)
    text(644, 399, "6.0 x 5.6 m enclosure   /   1.2 m clear aisle")
    line(542, 378, 831, 378)
    text(553, 358, "03    Paired risers", 7, True)
    text(553, 344, "S    Supply down     /     E    Extract up     /     D mm and m3/h")
    for x, role, col in [(659, "S", blue), (713, "E", orange)]:
        sign = -1 if x < 688 else 1
        line(x, 329, x, 199, col)
        box(x, 329, 5, 5, col)
        for j in range(n):
            y = 199 + j * 118 / max(1, n - 1)
            d = ducts["V" + role + str(j + 1)]
            line(x, y, x + sign * 83, y, col)
            box(x + sign * 83, y, 4, 4, col)
            text(
                x - 73 if sign < 0 else x + 12,
                y + 6,
                d["system"] + "   " + detail(d),
                4.05,
                True,
            )
            if sign < 0:
                text(677, y - 1.5, "L%02d" % (j + 1), 4.1, True)
    # Grid north is rotated back from the longitudinal frame.
    if "rotation_deg" in m.get("survey", {}):
        theta = math.radians(m["survey"]["rotation_deg"])
        u, v = math.sin(theta), math.cos(theta)
        x0, y0 = 518, 513
        x1, y1 = x0 + u * 9, y0 + v * 9
        line(x0 - u * 9, y0 - v * 9, x1, y1, "H-EQUIP")
        for sign in (-1, 1):
            line(
                x1,
                y1,
                x1 - u * 4 + sign * v * 1.55,
                y1 - v * 4 - sign * u * 1.55,
                "H-EQUIP",
            )
        text(514 + u * 13, 511 + v * 13, "GN", 3.25, True)
    hx, hy = xy(nodes["S" + str(i + 1)]["xyz"])
    stations = [xy(nodes[k]["xyz"])[0] for k in terms]
    ticks = sorted([a, *stations, hx, c])
    for x, X in zip(ticks, ticks[1:]):
        if X - x > 17:
            dim((x, high), (X, high), 12)
    sy = xy(nodes[terms[0]]["xyz"])[1]
    dim((c, low), (c, 704 - sy), 12)
    dim((c, 704 - sy), (c, sy), 12)
    dim((c, sy), (c, high), 12)
    for x0, role in [(659, -1), (713, 1)]:
        y0 = 257
        for dx in (-3, 3):
            line(
                x0, y0 + role * 5, x0 + dx, y0 - role * 3, blue if role < 0 else orange
            )
    text(14, 153, "04    Matched branch duties", 6.35, True)
    text(
        14,
        138,
        "Paired bores and trim pressures in supply / extract order. Main flows are cumulative. Verify balancing devices.",
    )
    for x, label in (
        (14, "PAIR"),
        (94, "RUNOUT mm"),
        (163, "FLOW m3/h"),
        (237, "MAIN mm"),
        (308, "MAIN m3/h"),
        (393, "RUN m"),
        (456, "TRIM Pa"),
    ):
        text(x, 118, label, 3.8, True)
    for y, row in schedule(r, i):
        line(14, y + 8, 531, y + 8)
        for x, s in row:
            text(x, y, s, 4.25)
    text(553, 152, "05    Design basis", 6.35, True)
    text(
        553,
        138,
        "All outdoor air    /    Sensible recovery    /    General extract only",
    )
    for idx, s in enumerate(
        [
            "Shaft sleeves and plant support subject to structural review.",
            "Select fire protection, controls and silencers before issue.",
            "Verify wall locations, terminal throw and occupied headroom.",
            "Schedules derived from reopened model. Confirm equipment curves.",
        ]
    ):
        text(553, 111 - 15 * idx, s, 3.92)
    text(13, 37, src + "    /    Floor plan  1 : " + str(scale), 4, True)
    text(13, 24, m["attribution"], 3.3)
    text(
        122,
        11,
        "Adapted outline and inferred storey heights. Proposed roof enclosure, penetrations and distribution. Verify before construction.",
        3.3,
    )
    text(650, 35, "HVAC    /    M-%03d" % (i + 1), 5.65, True)
    text(650, 22, "FOR REVIEW    /    FLOOR %02d" % (i + 1), 4.05, True)
    text(650, 10, "Check site orientation before setting out.", 3.25)
    return doc
