"""Shared floor distribution and coordinated wall penetrations in AutoCAD model space."""

from collections import Counter
import math
import ezdxf
import shapely as sh

from bsa.field import spaces
from .bank_space import solids


class Page:
    def __init__(self, m, name, title, scale, origin, *, register=False, not_to_scale=False):
        self.scale = scale
        self.origin = origin
        layers = {
            "A-WALL": (8, 18),
            "A-OPEN": (9, 13),
            "H-SUPPLY": (5, 50),
            "H-EXTRACT": (30, 35),
            "H-UNIT": (7, 40),
            "H-CUT": (3, 25),
            "H-GRID": (8, 13),
            "H-NOTE": (7, 18),
            "H-DIM": (7, 18),
        }
        self.doc = dict(
            schema="bsa.drawing-document/1",
            source=m["source"],
            units="mm",
            blocks={},
            entities=[],
            layers={k: dict(color=c, lineweight=w) for k, (c, w) in layers.items()},
            sheet=dict(
                paper="A1",
                scale=scale,
                title=title,
                number=name,
                typeface="sans",
                window=self.pt(0, 0) + self.pt(836, 588),
                reference_length=50 * scale,
            ),
        )
        not_to_scale = register or not_to_scale
        if not_to_scale:
            self.doc["sheet"]["not_to_scale"] = not_to_scale
        for y in [571, 534, 49]:
            self.line(6, y, 830, y)
        self.line(610, 5, 610, 49)
        self.text(
            347,
            576,
            m.get("label", "HVAC    /    VENTILATION    /    AIR BALANCE")
            if register
            else "HVAC    /    "
            + m["building"]
            + "    /    "
            + m["ifc_scope"]["storey"],
            3.7,
            True,
        )
        self.text(676, 576, "MECHANICAL    /    FOR REVIEW", 3.7, True)
        self.text(14, 549, title, 8, True)
        self.text(
            14,
            34,
            m["source"]
            if register
            else m["source"] + "    /    IFC    " + m["ifc_sha256"][:16],
            4,
            True,
        )
        self.text(14, 24 if register else 21, m["credit"], 3.1)
        self.text(
            139,
            9,
            m.get(
                "note",
                "Review pressure allowances, fan controls and damper authority before installation.",
            )
            if register
            else m.get(
                "plan_note",
                "Proposed service spaces and wall penetrations. Confirm structure, fire protection, access and equipment before use.",
            ),
            3.1,
        )
        self.text(
            623,
            29,
            name + ("    /    NTS" if not_to_scale else "    /    1 : " + str(scale)),
            6,
            True,
        )
        self.text(
            623,
            11,
            m.get("units", "Diameter in mm    /    Airflows in L/s")
            if register
            else m.get("plan_units", "Dimensions in mm    /    Airflows in m3/h"),
            3.4,
        )

    def pt(self, x, y):
        return [
            float(round(self.origin[0] + x * self.scale, 5)),
            float(round(self.origin[1] + y * self.scale, 5)),
        ]

    def put(self, kind, layer, **props):
        self.doc["entities"].append(
            dict(
                id="A" + str(1 + len(self.doc["entities"])),
                kind=kind,
                layer=layer,
                source=self.doc["source"],
                classification="given" if layer.startswith("A-") else "design_target",
                **props,
            )
        )

    def line(self, x, y, u, v, ink="H-GRID"):
        self.put("line", ink, start=self.pt(x, y), end=self.pt(u, v))

    def text(self, x, y, s, h=3.4, bold=False):
        self.put(
            "text",
            "H-NOTE",
            insert=self.pt(x, y),
            text=str(s),
            height=h * self.scale,
            rotation=0,
            **({"emphasis": "bold"} if bold else {}),
        )

    def dim(self, x, y, u, v, gap):
        self.put(
            "dimension",
            "H-DIM",
            p1=self.pt(x, y),
            p2=self.pt(u, v),
            distance=gap * self.scale,
            text_height=3.2 * self.scale,
        )

    def poly(self, points, ink):
        self.put("polyline", ink, points=[self.pt(*p) for p in points], closed=True)

    def world(self, x, y):
        return (
            (1000 * x - self.origin[0]) / self.scale,
            (1000 * y - self.origin[1]) / self.scale,
        )

    def table(self, x, y, width, cols, headers, data, pitch=13):
        for idx, row in enumerate([headers, *data]):
            yy = y - idx * pitch
            self.line(x, yy - 4, x + width, yy - 4)
            for col, value in zip(cols, row, strict=True):
                self.text(x + col, yy, value, 3.2 if idx else 3.1, idx == 0)


def pairs(m, measured):
    for bank in measured["banks"]:
        net = bank["network"]
        for key, row in bank["rooms"].items():
            room = m["ifc_rooms"][row["id"]]["number"]
            for i in range(row["count"]):
                mark = key[1:] + chr(65 + i)
                yield (
                    bank,
                    room,
                    mark,
                    row,
                    net["ducts"]["BS" + mark],
                    net["ducts"]["BE" + mark],
                )


def floor(m, level, measured):
    elements = [o for o in spaces.parse(m)[level["id"]] if o["category"] != "area"]
    boxes = [o["p"] for o in elements]
    for bank in measured["banks"]:
        boxes.extend(p for _, p, _, _ in solids(bank["network"]))
    for line in measured.get("condensate", {}).get("lines", {}).values():
        boxes.append(sh.Point(line["end"][:2]).buffer(0.13))
    x, y, u, v = sh.total_bounds(boxes)
    scale = next(
        (
            s
            for s in [25, 40, 50, 60, 75]
            if (u - x) * 1000 / s <= 766 and (v - y) * 1000 / s <= 195
        ),
        None,
    )
    if scale is None:
        raise ValueError("Shared air plan requires a split viewport")
    page = Page(
        m,
        "M-101",
        "01    Air distribution and terminal duties",
        scale,
        ((x + u) * 500 - 418 * scale, (y + v) * 500 - 405 * scale),
    )
    mixed = "air_balance" in measured["banks"][0]["network"]
    page.text(
        14,
        538,
        "S supply, E room extract to mixing box    /    OA intake, EA relief    /    Matched outdoor and relief duties    /    See M-501 for elevations"
        if mixed
        else "Balanced outdoor air and general extract    /    S for supply, E for extract    /    Each system level through the bank    /    See M-501 for elevations",
    )
    surveyed = {
        c
        for bank in measured["banks"]
        for r in bank["rooms"].values()
        for c in r.get("column_check", {}).get("columns", [])
    }
    for el in elements:
        obstruction = el["id"] in surveyed
        for p in sh.get_parts(el["p"]):
            page.poly(
                [page.world(*pt) for pt in list(p.exterior.coords)[:-1]],
                "A-WALL" if obstruction or el["kind"] == "WALL" else "A-OPEN",
            )
            if obstruction and p.equals(sh.box(*p.bounds)):
                x0, y0, x1, y1 = p.bounds
                a, d = page.world(x0, y0)
                e, f = page.world(x1, y1)
                for t in (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75):
                    x = a + (e - a) * max(0, t - 1)
                    y = d + (f - d) * min(1, t)
                    u = a + (e - a) * min(1, t)
                    v = d + (f - d) * max(0, t - 1)
                    page.line(x, y, u, v, "A-WALL")
    x0, y0, x1, y1 = sh.total_bounds([o["p"] for o in elements if o["kind"] == "WALL"])
    a, d = page.world(x0, y0)
    e, f = page.world(x1, y1)
    page.dim(a, d, e, d, -13)
    page.dim(22, f, 22, d, -10)
    page.line(792, 470, 792, 494, "H-UNIT")
    for dx in (-3, 3):
        page.line(792, 494, 792 + dx, 485, "H-UNIT")
    page.text(790, 499, "N", 4, True)
    ticks = sorted(
        {
            a,
            e,
            *[
                page.world(el["p"].centroid.x, 0)[0]
                for el in elements
                if el["kind"] == "WALL"
                and el["p"].bounds[2] - el["p"].bounds[0] < 0.5
                and el["p"].bounds[3] - el["p"].bounds[1] > 4
                and x0 + 1 < el["p"].centroid.x < x1 - 1
            ],
        }
    )
    anchor = a
    for right in ticks[1:]:
        if right - anchor > 22 and (right == e or e - right > 22):
            page.dim(anchor, f, right, f, 12)
            anchor = right
    for bank in measured["banks"]:
        net = bank["network"]
        for k, p, _, _ in solids(net):
            ink = "H-UNIT"
            if k in net["ducts"]:
                ink = (
                    "H-SUPPLY"
                    if net["ducts"][k]["system"] in ("S", "OA")
                    else "H-EXTRACT"
                )
                duct = net["ducts"][k]
                if duct["role"] == "main" and duct["m"] > 1.35:
                    cx, cy = page.world(p.centroid.x, p.centroid.y)
                    sign = math.copysign(1, duct["end"][0] - duct["start"][0])
                    for side in (-1, 1):
                        page.line(
                            cx - 1.9 * sign, cy + side * 0.92, cx + 1.9 * sign, cy, ink
                        )
            page.poly(
                [page.world(*point) for point in list(p.exterior.coords)[:-1]], ink
            )
            if k in net["nodes"]:
                n = net["nodes"][k]
                xx, yy = page.world(*n["xyz"][:2])
                if n["kind"] == "terminal":
                    w = (
                        500
                        * (n.get("diffuser", {}).get("module_mm", 520) / 1000)
                        / scale
                    )
                    page.line(xx - w, yy - w, xx + w, yy + w, "H-UNIT")
                    if k[0] == "S":
                        page.line(xx + w, yy - w, xx - w, yy + w, "H-UNIT")
                    page.text(xx - w - 12.2, yy - 1.1, k, 2.55, True)
                elif n["kind"] == "AHU":
                    page.text(xx - 10, yy + 3, k, 3.5, True)
                    page.text(
                        xx - 10, yy - 5, "%.0f" % bank["performance"]["plant"]["q"], 3.3
                    )
                elif n["kind"] == "heater":
                    page.line(xx - 1.5, yy, xx + 1.5, yy, "H-UNIT")
                    page.line(xx, yy - 1.5, xx, yy + 1.5, "H-UNIT")
                    page.text(xx - 17.5, yy - 1.2, k, 2.55, True)
                elif n["kind"] == "hood":
                    page.text(xx - 2.6, yy - 1, k[:2], 2.6, True)
                    if mixed:
                        weather = net["ducts"]["D" + k]
                        page.text(
                            xx - 4,
                            yy + (8 if k.startswith("EA") else -11),
                            "%.0f" % weather["q"],
                            3,
                            True,
                        )
                        page.text(
                            xx - 4,
                            yy + (13 if k.startswith("EA") else -16),
                            "D%.0f" % weather["mm"],
                            2.8,
                        )
        for cut in bank["cuts"]:
            xx, yy = page.world(*cut["centre_m"][:2])
            w = cut["depth_m"] * 500 / scale
            h = cut["opening_m"] * 500 / scale
            page.poly(
                [
                    (xx - w, yy - h),
                    (xx + w, yy - h),
                    (xx + w, yy + h),
                    (xx - w, yy + h),
                ],
                "H-CUT",
            )
    if "condensate" in measured:
        from . import bank_drain

        bank_drain.plot(page, measured["condensate"]["lines"])
    if "heat_rejection" in measured:
        page.text(
            484,
            538,
            "Outdoor plant M-401    /    Pairs M-701"
            if "combined" in measured["heat_rejection"]
            else "Heat pump pairs    /    See M-701 onwards",
            3.7,
            True,
        )
        page.text(665, 538, "Gravity drains    /    See M-502", 3.7, True)
    page.line(6, 282, 830, 282)
    page.text(14, 265, "02    Paired outlets", 6, True)
    page.text(
        170,
        267,
        "Each row serves one supply and one extract. Duties per terminal. Main bores and additional balancing losses in S / E order.",
        3.7,
    )
    page.line(418, 50, 418, 253)
    rows = []
    for bank, number, mark, r, s, t in pairs(m, measured):
        net = bank["network"]
        sides = bank["performance"]["sides"]
        pair = tuple(h + mark for h in "SE")
        rows.append(
            [
                number,
                mark,
                bank["tag"],
                r["terminal"]["model"],
                "%.0f" % s["q"],
                "%g" % s["mm"],
                "%.0f / %.0f" % tuple(net["ducts"]["M" + j]["mm"] for j in pair),
                "%.1f / %.1f" % tuple(sides[j[0]]["balance_pa"][j] for j in pair),
            ]
        )
    n = math.ceil(len(rows) / 2)
    if n > 14:
        raise ValueError("Paginate terminal schedule")
    for i, part in enumerate([rows[:n], rows[n:]]):
        page.table(
            14 + i * 410,
            245,
            397,
            [0, 45, 86, 126, 183, 236, 277, 340],
            ["ROOM", "PAIR", "AH", "MODEL", "m3/h", "D mm", "MAIN mm", "TRIM Pa"],
            part,
        )
    return page.doc


def section(m, level, measured):
    page = Page(m, "M-501", "01    Wall openings and installation section", 10, (0, 0))
    page.text(
        14,
        538,
        "Proposed square builders work    /    Centre coordinates in IFC axes    /    Confirm sleeves, insulation, fire stopping and lintels",
    )
    page.line(399, 49, 399, 533)
    for i, bank in enumerate(measured["banks"]):
        if i >= 6:
            raise ValueError("Air unit schedule needs extension")
    units = []
    cuts = []
    for bank in measured["banks"]:
        tag = bank["tag"]
        net = bank["network"]
        plant = bank["performance"]["plant"]
        units.append(
            [
                "AH" + tag,
                bank["unit"],
                "%.0f" % plant["q"],
                "%.2f" % plant["cooling_coil_kw"],
                "%.2f" % plant["frost_bypass_heat_kw"],
                "%.1f / %.1f" % tuple(plant["static_pa"]),
            ]
        )
        for c in bank["cuts"]:
            d = net["ducts"][c["duct"]]
            cuts.append((c, d))
    cuts.sort(key=lambda k: (k[0]["centre_m"][0], k[0]["centre_m"][1]))
    if len(cuts) > 35:
        raise ValueError("Paginate opening schedule")
    page.text(411, 511, "02    Penetration register", 6, True)
    page.table(
        411,
        493,
        407,
        [0, 59, 122, 163, 214, 269, 316, 365],
        ["MAIN", "WALL", "D", "SIDE", "X", "Y", "Z", "DEPTH"],
        [
            [
                c["duct"],
                c["wall"],
                "%.0f" % d["mm"],
                "%g" % (1000 * c["opening_m"]),
                *[("%.2f" % (t * 1000)).rstrip("0").rstrip(".") for t in c["centre_m"]],
                ("%.2f" % (1000 * c["depth_m"])).rstrip("0").rstrip("."),
            ]
            for c, d in cuts
        ],
        12,
    )
    c, d = max(cuts, key=lambda q: q[1]["mm"])
    page.text(
        14,
        511,
        "Section through " + c["duct"] + "    /    Wall " + c["wall"],
        5.5,
        True,
    )
    # True-size transverse wall profile through the largest opening.
    x = 125
    base = 198
    r = d["mm"] / 20
    half = c["opening_m"] * 50
    y = base + (c["centre_m"][2] - level["z"]) * 100
    top = base + level["h"] * 100
    page.poly([(50, base), (200, base), (200, top), (50, top)], "A-WALL")
    page.poly(
        [
            (x - half, y - half),
            (x + half, y - half),
            (x + half, y + half),
            (x - half, y + half),
        ],
        "H-CUT",
    )
    page.put("circle", "H-UNIT", center=page.pt(x, y), radius=r * 10)
    page.line(44, base, 210, base, "H-UNIT")
    page.line(x - 42, y, x + 42, y)
    page.line(x, y - 38, x, top + 4)
    page.dim(x - half, y - half, x + half, y - half, -22)
    page.dim(50, base, 50, y, 21)
    page.dim(200, base, 200, top, -19)
    page.text(60, base + 10, "FFL   +%.3f m" % level["z"], 3.4)
    for i, (name, value) in enumerate(
        [
            ("ROUND DUCT", "D%.0f mm" % d["mm"]),
            ("OPENING", "%.0f mm square" % (c["opening_m"] * 1000)),
            ("EDGE CLEARANCE", "%.1f mm" % ((half - r) * 10)),
            ("WALL THICKNESS", "%.0f mm" % (c["depth_m"] * 1000)),
            ("HEAD TO SOFFIT", "%.1f mm" % ((top - y - half) * 10)),
        ]
    ):
        page.text(257, 455 - 38 * i, name, 3.2, True)
        page.text(257, 443 - 38 * i, value, 5)
    page.text(257, 252, "Review residual wall heads.", 3.35, True)
    page.text(257, 240, "No structural approval.", 3.35)
    page.text(257, 228, "No fire damper selected.", 3.35)
    page.text(257, 216, "Confirm before cutting.", 3.35)
    page.text(
        14,
        170,
        "03    Air handling units and DX coils"
        if "heat_rejection" in measured
        else "03    Packaged air unit targets",
        6,
        True,
    )
    page.table(
        14,
        151,
        373,
        [0, 53, 102, 153, 218, 281],
        ["UNIT", "TYPE", "m3/h", "COIL kW", "HEAT kW", "S / E Pa"],
        units,
        12,
    )
    page.text(
        14,
        59,
        "Thermal duties at design conditions. Confirm bypass heating, condensate disposal and fan curves.",
        3.25,
    )
    return page.doc


def verify(doc, path):
    """Coordinate-keyed check of every visible text entity on the reopened DWG."""

    def value(pt, s):
        # Match Page.pt's five-place model grid. Coarser rounding can put an
        # authored half-step and its DWG round-trip on opposite sides of a tie.
        return (round(pt[0], 5), round(pt[1], 5), " ".join(s.split()))

    required = Counter(
        value(e["insert"], e["text"]) for e in doc["entities"] if e["kind"] == "text"
    )
    found = Counter(
        value(t.dxf.insert, t.dxf.text)
        for t in ezdxf.readfile(path).modelspace().query("TEXT")
        if t.dxf.layer == "H-NOTE"
    )
    if required != found:
        raise ValueError(
            "Shared air DWG text "
            + str(list((required - found) or (found - required))[:2])
        )
    return sum(found.values())


def controls(m, level, measured):
    from .bank_prestart import legend

    """Electrical allowances, air settings and simulated evidence in the native set."""
    page = Page(m, "M-601", "01    Room controls and terminal heat", 1, (0, 0), not_to_scale=True)
    annual = measured["annual"]
    page.text(
        14,
        538,
        "Control schedule    /    Match HT tags to M-101    /    Hourly averages from a design simulation    /    Confirm all products and settings on site.",
    )
    numbers = {r["key"]: m["ifc_rooms"][r["id"]]["number"] for r in level["rooms"]}
    data = []
    heat = []
    for bank in measured["banks"]:
        for k, r in bank["rooms"].items():
            t = annual["zones"][k]
            net = bank["network"]
            tags = sorted(
                tag
                for tag, n in net["nodes"].items()
                if n.get("room") == k and n["kind"] == "heater"
            )
            for name in tags:
                n = net["nodes"][name]
                leg = "B" + n["terminal"]
                heat.append(
                    [
                        name,
                        numbers[k],
                        n["terminal"],
                        "%.0f" % n["heater_w"],
                        "%g" % n["loss_pa"],
                        "%g" % net["ducts"][leg]["mm"],
                        "%.0f" % net["ducts"][leg]["q"],
                        "%.2f" % net["ducts"][leg]["velocity_ms"],
                    ]
                )
            data.append(
                [
                    numbers[k],
                    k,
                    t["unit"],
                    str(t["people"]),
                    str(r["count"]),
                    "%.1f" % (t["supply_lps"] * 3.6),
                    "%.1f" % (t["min_on_lps"] * 3.6),
                    "  ".join(tags) or "-",
                    "%.0f" % t["trim_w"],
                    "%.1f" % t["trim_kwh"],
                    "%.2f" % t["unmet_h"],
                    "%.1f%%" % (t["comfort"]["fraction"] * 100),
                    "%.1f%%" % (t["sensitivity"]["fraction"] * 100),
                ]
            )
    if len(data) > 18 or len(heat) > 10:
        raise ValueError("Paginate shared control schedule")
    page.table(
        14,
        508,
        804,
        [0, 54, 107, 173, 223, 265, 338, 402, 508, 570, 633, 689, 750],
        [
            "ROOM",
            "ZONE",
            "UNIT",
            "PAX",
            "QTY",
            "SUPPLY",
            "OA SET",
            "TERMINAL HEAT",
            "SUM W",
            "kWh",
            "UNMET h",
            "BASE",
            "CHECK",
        ],
        sorted(data),
        12,
    )
    page.text(
        14,
        269,
        "QTY per air stream. SUPPLY and OA SET in m3/h. kWh for local electric heat only. UNMET counts occupied hours outside heating or cooling limits.",
        3.5,
    )
    page.text(
        14,
        256,
        "BASE and CHECK show simultaneous PMV and PPD compliance at %.2f and %.2f m/s respectively. Confirm air speeds and distribution by measurement."
        % (annual["vr_ms"], annual["sensitivity_ms"]),
        3.5,
    )
    page.line(6, 241, 830, 241)
    page.text(14, 220, "02    In-line electric heaters", 6, True)
    if heat:
        page.table(
            14,
            201,
            400,
            [0, 60, 119, 178, 218, 256, 303, 356],
            ["MARK", "ROOM", "OUTLET", "W", "Pa", "D mm", "m3/h", "m/s"],
            sorted(heat),
            12,
        )
    else:
        page.text(14, 197, "No local electric heaters proposed.", 4)
    page.line(425, 49, 425, 241)
    page.text(440, 220, "03    Operating targets", 6, True)
    wet = any("coil_contact" in bank for bank in measured["banks"])
    message = (
        "Refer to the controls report for the simulated sequence and annual demand."
    )
    if settings := measured.get("seasonal_c"):
        winter, summer = next(iter(settings.values()))
        labels = ", ".join(sorted(numbers[k] for k in settings))
        if len(labels) > 38:
            labels = "See seasonal register"
        message = "Oct-Apr %.2f C / May-Sep %.2f C    |    %s" % (
            winter,
            summer,
            labels,
        )
        if not all(v == [winter, summer] for v in settings.values()):
            grouped = {}
            for key, profile in settings.items():
                grouped.setdefault(tuple(profile), []).append(numbers[key])
            message = "Oct-Apr / May-Sep    " + "     ".join(
                "%.2f / %.2f C    %s" % (a, b, ", ".join(sorted(tags)))
                for (a, b), tags in sorted(grouped.items())
            )
            if len(message) > 86:
                message = (
                    "Seasonal heat settings vary by room. See the performance report."
                )
    limits = [
        "AH%s   %.1f%%" % (u["tag"], 100 * u["winter_limit"])
        for u in measured["banks"]
        if "winter_limit" in u
    ]
    if limits:
        notice = "Oct-Apr upper request in room band    " + "    ".join(limits)
        page.text(
            440,
            79,
            notice
            if len(notice) <= 86
            else "See performance report for winter upper requests by unit.",
            3.6,
        )
    for i, s in enumerate(
        [
            legend(measured["banks"]),
            "Close coil bypass on dew point risk. Recheck capacity and trim heat."
            if wet
            else "Local heat modulates within the room setpoint band. The AHU reheats separately.",
            message,
            "Check electrical feeds, flow interlocks, temperature limits, access and fire provisions.",
            "Confirm straight lengths, heater loss and duct supports with the selected supplier.",
            "Illustrative equipment envelope only. No construction or product approval.",
        ]
    ):
        page.text(440, 195 - i * 20, s, 4)
    page.text(
        440,
        65,
        "Annual HVAC estimate for the selected rooms    /    %.1f kWh electric"
        % annual["hvac_kwh"],
        4,
        True,
    )
    return page.doc
