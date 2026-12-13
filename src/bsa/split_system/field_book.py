"""Printable air and sound records keyed to the reopened split-system issue."""

import math
from io import BytesIO

import shapely as sh

from bsa.field import spaces
from .air_log import excursion_targets

INK = "#12394B"
MUTED = "#495F69"
SEA = "#007567"
ALERT = "#A33912"
TINT = "#E8F3F2"
RULE = "#C9DADA"


def value(n, digits=1):
    return "________" if n is None else f"{n:.{digits}f}"


def observed(v):
    return "Yes" if v is True else "No" if v is False else "________"


def symbols(points):
    """Keep both the numbered tags and the actual observation locations visible."""
    anchors = [sh.Point(point) for point in points]
    labels, leaders = [], []
    offsets = [(0, 0)] + [
        (r * math.cos(i * math.pi / 8), r * math.sin(i * math.pi / 8))
        for r in (21, 34, 48, 64)
        for i in range(16)
    ]
    for index, anchor in enumerate(anchors):
        others = anchors[:index] + anchors[index + 1 :]
        # At coincident or very close origins the first few points of two
        # leaders may share the same symbol. Keep the labels separate.
        for clearance, (dx, dy) in ((d, off) for d in (5, 0) for off in offsets):
            x, y = anchor.x + dx, anchor.y + dy
            if not (46 <= x <= 367 and 124 <= y <= 318):
                continue
            tag = sh.Point(x, y)
            line = sh.LineString([anchor, tag]) if dx or dy else anchor
            if (
                all(tag.distance(q) >= 18 and line.distance(q) >= 10 for q in labels)
                and all(
                    tag.distance(q) >= 12
                    and line.distance(q) >= min(clearance, anchor.distance(q) - 1e-6)
                    for q in others
                )
                and all(
                    tag.distance(leader) >= 10 and not line.crosses(leader)
                    for leader in leaders
                )
            ):
                labels.append(tag)
                leaders.append(line)
                yield (x, y)
                break
        else:
            raise ValueError("Cannot place field symbol")


def location_plan(pdf, polygon, sample, equipment):
    """One metric XY projection. Separate labels from nearby terminals with leaders."""
    a, b, u, v = polygon.bounds
    scale = min(304 / (u - a), 180 / (v - b))

    def xy(p):
        return 206 + scale * (p[0] - (a + u) / 2), 221 - scale * (p[1] - (b + v) / 2)

    path = pdf.c.beginPath()
    for poly in getattr(polygon, "geoms", [polygon]):
        for ring in [poly.exterior, *poly.interiors]:
            p, *tail = map(xy, ring.coords)
            path.moveTo(p[0], 595 - p[1])
            for x, y in tail:
                path.lineTo(x, 595 - y)
            path.close()
    pdf.c.setStrokeColor(INK)
    pdf.c.setFillColor("#F0F6F6")
    pdf.c.drawPath(path, stroke=1, fill=1, fillMode=0)
    groups = {}
    for p in sample:
        loc = tuple(p["xyz_m"][:2])
        groups.setdefault(loc, chr(65 + len(groups)))
    markers = [(xy(p), k, SEA) for p, k in groups.items()]
    markers.extend((xy(p), k, INK) for k, p in equipment.items())
    positions = symbols([point for point, _, _ in markers])
    for ((x, y), label, color), (px, py) in zip(markers, positions, strict=True):
        if (px, py) != (x, y):
            pdf.c.setStrokeColor(color)
            pdf.c.setFillColor(color)
            r = 7.5 / math.hypot(x - px, y - py)
            pdf.c.line(x, 595 - y, px + (x - px) * r, 595 - py - (y - py) * r)
            pdf.c.circle(x, 595 - y, 2, stroke=0, fill=1)
        pdf.c.setFillColor(color)
        pdf.c.circle(px, 595 - py, 7.5, stroke=0, fill=1)
        pdf.text(px - 3, py + 3, label, 9, "#FFFFFF", True)
    return groups


class Book:
    def __init__(self, building, review, checksum):
        from reportlab.pdfgen.canvas import Canvas

        self.buffer = BytesIO()
        self.c = Canvas(self.buffer, pagesize=(842, 595), invariant=1)
        self.c.setTitle("Cooling measurements | " + str(building))
        self.c.setAuthor("Building Services BIM Agent")
        self.review = review
        self.excursions = (
            set(excursion_targets(review["air_log"], review))
            if "air_log" in review
            else set()
        )
        self.checksum = checksum
        self.building = building
        self.titles = []

    def text(self, x, y, t, size=10, color=MUTED, bold=False, end=806):
        font = "Helvetica-Bold" if bold else "Helvetica"
        t = str(t)
        width = self.c.stringWidth(t, font, size)
        if width > end - x:
            size *= (end - x) / width
        if size < 7:
            raise ValueError("Field book text overflows")
        self.c.setFillColor(color)
        self.c.setFont(font, size)
        self.c.drawString(x, 595 - y, t)

    def row(self, y, xs, labels, end=806, *, heading=False, color=INK):
        self.c.setFillColor(TINT if heading else RULE)
        if heading:
            self.c.rect(xs[0] - 4, 595 - y - 5, end - xs[0] + 4, 19, fill=1, stroke=0)
        else:
            self.c.rect(xs[0] - 4, 595 - y - 5, end - xs[0] + 4, 0.45, fill=1, stroke=0)
        for x, limit, t in zip(xs, xs[1:] + [end], labels, strict=True):
            self.text(x, y, t, 9.5, color, heading, limit - 5)

    def page(self, title):
        if self.titles:
            self.c.showPage()
        self.titles.append(title)
        report = self.review
        self.text(
            36,
            32,
            "BSA     /     COOLING TESTS       |       BUILDING  " + str(self.building),
            10,
            SEA,
            True,
            455,
        )
        self.text(
            469,
            32,
            f"FIELD CHECK   {report['status'].upper()}      /      {len(report['failed'])} failed     /     {len(report['pending'])} pending",
            10,
            ALERT,
            True,
        )
        self.text(36, 66, title, 23, INK, True)
        mode = (
            "Mapped CSV"
            if "air_log" in report
            else "Manual record"
            if report.get("record_sha256")
            else "No original record"
        )
        self.text(
            36,
            87,
            mode
            + "    |    Clean filter, H tap, all circuits cooling. Blanks need observations. Flagged samples require separate review.",
        )
        self.text(36, 548, "RVT   " + report["basis"]["Revit"], 8)
        self.text(36, 562, "Field review SHA256   " + self.checksum, 8)
        self.text(
            465, 548, "Date __________________   Technician __________________________"
        )
        self.text(
            465, 562, "Check calibration and locations. No construction approval.", 9
        )
        self.text(771, 562, f"{len(self.titles):02d}", 10, INK, True)

    def room(self, zone, receipt, doc):
        key = zone["key"]
        station = doc["rooms"][key]
        row = self.review["rooms"][key]
        tests = self.review["criteria"]
        self.page(f"Room {key}    /    Floor {zone['floor']}    /    Air distribution")
        self.text(
            36,
            110,
            "Survey XY in metres    |    +Y up    |    S supply    R return    A-D test points",
            9,
            SEA,
            True,
            382,
        )
        units = {}
        for prefix, tag in (("S", "supply"), ("R", "return")):
            item = receipt["items"][prefix + key[1:]]
            if item["uid"] != station[tag + "_uid"]:
                raise ValueError("Terminal identity")
            units[prefix] = item["xyz"]
        groups = location_plan(self, spaces.polygon(zone), station["traverse"], units)
        self.text(
            36,
            339,
            "Plan for location only. Set out using the survey coordinates below.",
            9,
        )
        xs = [40, 101, 192, 287]
        self.row(363, xs, ["Point", "X  m", "Y  m", "Test IDs"], 379, heading=True)
        for i, ((x, y), letter) in enumerate(groups.items()):
            refs = [
                str(n)
                for n, p in enumerate(station["traverse"], 1)
                if tuple(p["xyz_m"][:2]) == (x, y)
            ]
            self.row(
                383 + 18 * i,
                xs,
                [letter, value(x, 4), value(y, 4), ", ".join(refs)],
                379,
            )
        self.text(36, 462, "Reopened terminals   /   Revit UniqueId", 9, SEA, True)
        for i, (letter, role) in enumerate([("S", "supply"), ("R", "return")]):
            self.text(
                36,
                479 + 16 * i,
                letter + "    " + station[role + "_uid"],
                9,
                INK,
                False,
                381,
            )
        self.text(
            36,
            519,
            f"Drain test   {observed(station['drain_test_ok'])}       Downstream receptor   {observed(station['receptor_verified'])}",
            10,
            INK,
            True,
            380,
        )
        right = [402, 488, 571, 651, 726]
        self.row(
            111,
            right,
            ["Quantity", "Design", "Reported", "Test band", "Unit"],
            heading=True,
        )
        for i, (label, ref, actual, tol, unit) in enumerate(
            [
                (
                    "Supply",
                    row["target_lps"],
                    row["supply_lps"],
                    row["target_lps"] * tests["flow_tolerance"],
                    "L/s",
                ),
                (
                    "Return",
                    row["target_lps"],
                    row["return_lps"],
                    row["target_lps"] * tests["flow_tolerance"],
                    "L/s",
                ),
                (
                    "Static",
                    row["fan_pa"],
                    row["static_pa"],
                    tests["static_tolerance_pa"],
                    "Pa",
                ),
            ]
        ):
            outside = actual is not None and abs(actual - ref) > tol
            channel = ("supply_lps", "return_lps", "static_pa")[i]
            attention = key + "/" + channel in self.excursions
            suffix = "  FAIL" if outside else "  Flag" if attention else ""
            self.row(
                133 + 21 * i,
                right,
                [
                    label + suffix,
                    value(ref, 2),
                    value(actual, 2),
                    "+/- " + value(tol, 2),
                    unit,
                ],
                color=ALERT if outside or attention else INK,
            )
        supply, ret = row["supply_lps"], row["return_lps"]
        gap = abs(supply - ret) if None not in (supply, ret) else None
        limit = row["target_lps"] * tests["imbalance_fraction"]
        imbalance = key + " imbalance" in self.review["failed"]
        self.text(
            398,
            199,
            f"Control   {value(station['control_c'], 2)} C      Flow difference   {value(gap, 2)} L/s      Limit   {limit:.2f} L/s"
            + ("    FAIL" if imbalance else ""),
            9.5,
            ALERT if imbalance else INK,
            True,
        )
        cols = [402, 466, 523, 598, 673, 743]
        self.row(
            222,
            cols,
            ["ID / XY", "Z  m", "Air  C", "m/s", "EDT  C", "Band"],
            heading=True,
        )
        calculated = {tuple(x["xyz_m"]): x for x in row["points"]}
        for n, p in enumerate(station["traverse"], 1):
            xyz = p["xyz_m"]
            hit = calculated.get(tuple(xyz))
            code = f"{n:02d}   {groups[tuple(xyz[:2])]}"
            verdict = ("In" if hit["in_band"] else "Out") if hit else "Open"
            if verdict != "Out" and f"{key}/{n}/speed_ms" in self.excursions:
                verdict = "Flag"
            self.row(
                223 + 19 * n,
                cols,
                [
                    code,
                    value(xyz[2]),
                    value(p["temperature_c"], 2),
                    value(p["speed_ms"], 3),
                    value(hit["edt_c"] if hit else None, 2),
                    verdict,
                ],
                color=ALERT if verdict in ("Out", "Flag") else INK,
            )
        lo, hi = tests["edt_c"]
        band = "incomplete" if row["fraction"] is None else f"{row['fraction']:.1%}"
        outside = key + " cooling distribution" in self.review["failed"]
        self.text(
            398,
            475,
            f"Z above finished floor. EDT {lo:g} to {hi:g} C. Speed below {tests['max_air_speed_ms_exclusive']:g} m/s. Target {tests['min_in_band']:.0%}.",
            9,
        )
        self.text(
            398,
            494,
            "Cooling traverse   "
            + band
            + ("   FAIL" if outside else "")
            + "     /     Check all 12 readings against the original log.",
            9.5,
            ALERT if outside else SEA,
            True,
        )
        same = self.review.get("air_log", {}).get("simultaneous", {})
        pair = same.get("flow", {}).get(key, {})
        traverse = same.get("cooling", {}).get(key, {})
        self.text(
            398,
            514,
            f"Same-time exceptions    Flow {pair.get('above_limit', '-')} of {pair.get('samples', '-')}    Distribution {traverse.get('below_limit', '-')} of {traverse.get('samples', '-')}    (- means unavailable)",
            9,
        )

    def windows(self, noise):
        limit = self.review["criteria"]["window_dba"]
        receivers = [w for level in noise.values() for w in level["receivers"]]
        if len(receivers) != len(self.review["windows"]) or {
            w["id"] for w in receivers
        } != set(self.review["windows"]):
            raise ValueError("Missing or duplicated window station")
        receivers.sort(key=lambda w: (w["xyz"][2], w["id"]))
        xs = [40, 147, 228, 311, 386, 472, 561, 652, 739]
        for start in range(0, len(receivers), 18):
            part = receivers[start : start + 18]
            self.page(
                f"Window sound    /    {start + 1}-{start + len(part)} of {len(receivers)}"
            )
            self.text(
                36,
                110,
                f"Window centres in survey metres. All sound levels in dBA. Project test limit {limit:g} dBA for total sound including background.",
                10,
                SEA,
                True,
            )
            self.row(
                137,
                xs,
                [
                    "Station",
                    "X  m",
                    "Y  m",
                    "Z  m",
                    "Model",
                    "Bound",
                    "Reported",
                    "Limit",
                    "Check",
                ],
                heading=True,
            )
            for i, w in enumerate(part):
                p = self.review["windows"][w["id"]]
                actual = p["dba"]
                state = (
                    "Open"
                    if actual is None
                    else ("High" if actual > limit else "Within")
                )
                if state != "High" and f"window/{w['id']}/dba" in self.excursions:
                    state = "Flag"
                self.row(
                    158 + 19 * i,
                    xs,
                    [
                        w["id"],
                        *(value(q, 3) for q in w["xyz"]),
                        value(w.get("centre_dba", w["sum_dba"]), 2),
                        value(w["upper_dba"], 2) if "upper_dba" in w else "n/a",
                        value(actual, 2),
                        value(limit),
                        state,
                    ],
                    color=ALERT if state in ("High", "Flag") else INK,
                )
            self.text(
                36,
                508,
                "Model uses the centre point. Bound combines the nearest point per source over the window where available. Both exclude background.",
                9.5,
            )
            self.text(
                36,
                524,
                "Confirm the actual receiver position and simultaneous cooling conditions. Check local noise requirements separately.",
                9.5,
            )

    def finish(self):
        from pypdf import PdfReader

        self.c.save()
        pages = PdfReader(self.buffer).pages
        for page, title in zip(pages, self.titles, strict=True):
            words = " ".join(page.extract_text().split())
            if not all(
                token in words
                for token in (
                    " ".join(title.split()),
                    self.checksum,
                    self.review["basis"]["Revit"],
                )
            ):
                raise ValueError("Field book page readback")
        return self.buffer.getvalue()


def render(building, zones, receipt, doc, service, review, checksum):
    book = Book(building, review, checksum)
    for zone in zones:
        book.room(zone, receipt, doc)
    book.windows(service["noise"])
    return book.finish(), len(book.titles)
