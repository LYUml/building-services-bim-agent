"""Pressure budget and controls, one page per ventilation unit."""

from reportlab.lib.colors import HexColor
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from pypdf import PdfReader

from .air_register import SIDES, point

INK = "#163246"
MUTED = "#465F70"
ACCENT = "#006F68"
PALETTE = ("#204B64", "#3A8394", "#00A086", "#E49937", "#9563A1")


def parts(s):
    return (
        s["unit_pa"],
        s["weather"]["duct_pa"],
        s["paths"][s["critical"]]["duct_pa"],
        s["terminal_pa"],
        s["reserve_pa"],
    )


def publish(out, data, record, *, drainage=None):
    from . import drain_register

    units = data["after"]["equipment"]
    drains = list(drain_register.pages(drainage)) if drainage else []
    count = len(units) + len(drains)
    prior = data["before"].get("equipment", {})
    page = Canvas(str(out), pagesize=(595, 842), pageCompression=True, invariant=True)
    page.setTitle(
        "Mechanical services performance"
        if drainage
        else "Ventilation performance and air balance"
    )
    page.setAuthor("Building Services BIM Agent")

    def text(x, y, value, size=9, color=INK, bold=False, *, width=520, right=False):
        face = "Helvetica-Bold" if bold else "Helvetica"
        if not value.isascii() or stringWidth(value, face, size) > width:
            raise ValueError("Check report font or width for " + value)
        page.setFillColor(HexColor(color))
        page.setFont(face, size)
        (page.drawRightString if right else page.drawString)(x, y, value)

    def rect(x, y, w, h, color):
        page.setFillColor(HexColor(color))
        page.rect(x, y, w, h, stroke=0, fill=1)

    for i, (mark, unit) in enumerate(sorted(units.items()), 1):
        old = prior.get(mark, {}).get("sides", {})
        sides = unit["sides"]
        rect(0, 826, 595, 16, ACCENT)
        text(36, 796, "MECHANICAL    /    VENTILATION", 9, ACCENT, True)
        text(
            559,
            796,
            f"DESIGN REVIEW      {i:02d} / {count:02d}",
            9,
            MUTED,
            True,
            right=True,
        )
        text(36, 756, mark + "    Ventilation performance", 21, INK, True)
        text(
            36,
            735,
            "Steady design point from the reopened model. Treat fan curves as project inputs pending verification.",
            10,
            MUTED,
        )
        rect(36, 654, 523, 63, "#EEF4F5")
        total = sum(s["fan_w"] for s in sides.values())
        minima = min(point(unit, s)["margin_pa"] for s in sides)
        for x, label, value in [
            (48, "Outdoor supply", f"{sides['S']['q_m3s'] * 1000:.2f} L/s"),
            (219, "Fan input estimate", f"{total:.2f} W"),
            (392, "Least pressure margin", f"{minima:.2f} Pa"),
        ]:
            text(x, 697, label, 9, MUTED)
            text(x, 668, value, 16, INK, True, width=152)

        text(36, 622, "Operating points", 14, INK, True)
        text(
            559,
            622,
            "Cabinet " + unit["selection"]["selected"],
            10,
            ACCENT,
            True,
            width=220,
            right=True,
        )
        columns = (36, 123, 208, 277, 358, 429, 497, 555)
        headings = (
            "Side",
            "Index path",
            "L/s",
            "Clean Pa",
            "Loaded Pa",
            "Margin Pa",
            "Speed %",
            "Fan W",
        )
        for j, (x, head) in enumerate(zip(columns, headings)):
            text(x, 601, head, 8, MUTED, True, right=j > 1)
        for j, (side, label) in enumerate(SIDES.items()):
            s = sides[side]
            ref = point(unit, side)
            values = (
                label,
                s["critical"],
                "%.2f" % (s["q_m3s"] * 1000),
                "%.2f" % s["clean_pa"],
                "%.2f" % s["loaded_pa"],
                "%.2f" % ref["margin_pa"],
                "%.2f" % (ref["speed_ratio"] * 100),
                "%.2f" % s["fan_w"],
            )
            y = 579 - 22 * j
            rect(36, y + 14, 523, 0.5, "#CEDADD")
            for k, (x, val) in enumerate(zip(columns, values)):
                text(
                    x,
                    y,
                    val,
                    9,
                    INK,
                    k in (0, 1),
                    width=(78, 75, 51, 62, 70, 62, 60, 53)[k],
                    right=k > 1,
                )
        text(36, 522, "Pressure along the index paths", 14, INK, True)
        text(559, 522, "Pa", 10, MUTED, True, right=True)
        for x, colour, title in zip(
            (36, 149, 256, 366, 469),
            PALETTE,
            ("Cabinet", "Weather duct", "Room duct", "Terminal", "Reserve"),
        ):
            rect(x, 494, 7, 7, colour)
            text(x + 12, 494, title, 8.5, MUTED, True)
        scale = 442 / max(s["loaded_pa"] for s in sides.values())
        for j, (side, label) in enumerate(SIDES.items()):
            y = 460 - 46 * j
            text(36, y + 4, label, 9, INK, True)
            left = 116
            segments = parts(sides[side])
            for v, colour in zip(segments, PALETTE):
                rect(left, y, v * scale, 14, colour)
                left += v * scale
            for x, v in zip((48, 161, 268, 378, 481), segments):
                text(x, y - 14, f"{v:.2f}", 9, INK)
        text(36, 365, "Change from the input model", 14, INK, True)
        if old:
            for j, (side, label) in enumerate(SIDES.items()):
                a, b = old[side], sides[side]
                y = 341 - j * 22
                text(36, y, label, 9, ACCENT, True)
                text(
                    115, y, a["critical"] + "  to  " + b["critical"], 9, INK, width=145
                )
                text(
                    350,
                    y,
                    "%+.2f L/s" % ((b["q_m3s"] - a["q_m3s"]) * 1000),
                    9,
                    INK,
                    right=True,
                )
                text(
                    456,
                    y,
                    "%+.2f Pa" % (b["loaded_pa"] - a["loaded_pa"]),
                    9,
                    INK,
                    right=True,
                )
                text(556, y, "%+.2f W" % (b["fan_w"] - a["fan_w"]), 9, INK, right=True)
        else:
            text(
                36,
                338,
                "Prior model flows could not establish a complete comparison. See pressure.json.",
                9,
                MUTED,
            )
        rect(36, 296, 523, 0.7, "#CEDADD")
        text(36, 271, "Basis and outstanding checks", 13, INK, True)
        notes = [
            "Straight duct losses use reopened lengths, bores and flows. Fitting coefficients and terminal losses",
            "come from the project assumptions. See Duties.json for the pressure basis and fan curves.",
            "Fan speed follows ideal similarity at fixed density. Speed range and damper settings require verification.",
            "The pressure allowance includes the stated reserve. Fan power excludes other plant and annual operation.",
            "Confirm installation clearances, sound, occupied-zone air movement and measured flow separately.",
            f"Host warnings in the complete model    {record['after']['warnings']}      Other service findings    {record['other_findings']}. See the reopen records.",
        ]
        for j, note in enumerate(notes):
            text(36, 249 - j * 15, note, 9, MUTED, width=525)
        text(36, 137, "Evidence    /    SHA-256", 10, INK, True)
        for j, (key, title) in enumerate(
            (
                ("model_sha256", "RVT"),
                ("design_sha256", "Design"),
                ("capture_sha256", "Capture"),
            )
        ):
            text(36, 117 - j * 15, title, 8, MUTED, True)
            text(107, 117 - j * 15, data[key], 8, MUTED, width=445)
        rect(36, 64, 523, 0.8, ACCENT)
        text(
            36,
            43,
            "DESIGN ESTIMATE    /    FIELD VERIFICATION REQUIRED",
            8,
            ACCENT,
            True,
        )
        text(559, 43, mark, 9, INK, True, right=True)
        page.showPage()
    for i, branches in enumerate(drains, len(units) + 1):
        drain_register.report(page, drainage, branches, i, count, text, rect)
    page.save()
    pages = PdfReader(out).pages
    if len(pages) != count:
        raise ValueError("Missing performance pages")
    for page, branches in zip(pages[len(units) :], drains, strict=True):
        body = " ".join(page.extract_text().split())
        for r in branches:
            v = drain_register.values(r)
            if " ".join(v[i] for i in (0, 1, 3, 4, 8, 9, 10, 11, 12)) not in body:
                raise ValueError("Report differs for drain " + r["source"])
    for page, (mark, unit) in zip(
        pages[: len(units)], sorted(units.items()), strict=True
    ):
        content = page.extract_text()
        wanted = [
            mark,
            data["model_sha256"],
            data["capture_sha256"],
            data["design_sha256"],
        ]
        for s in unit["sides"].values():
            wanted.extend([s["critical"], "%.2f" % s["loaded_pa"], "%.2f" % s["fan_w"]])
        if any(token not in content for token in wanted):
            raise ValueError("Report readback differs from pressure replay")
    return len(pages)
