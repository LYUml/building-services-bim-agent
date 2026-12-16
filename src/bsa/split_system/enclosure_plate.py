"""Private section review plates from raw BIM geometry. No occupancy classification."""

import math
from pathlib import Path
import shapely as sh


def generate(data, destination):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.pdfgen.canvas import Canvas
    from pypdf import PdfReader
    from bsa.source_refs import file_hash

    doc = Canvas(str(destination), pagesize=landscape(A3))
    doc.setTitle("Wall and opening survey")
    ink = "#132F42"
    secondary = "#455F6E"
    teal = "#126863"
    gold = "#955400"

    def text(x, y, message, size=10, bold=False, colour=ink):
        doc.setFillColor(HexColor(colour))
        doc.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        doc.drawString(x, y, str(message))

    def line(x, y, u, v, col=ink, thick=0.6):
        doc.setStrokeColor(HexColor(col))
        doc.setLineWidth(thick)
        doc.line(x, y, u, v)

    def square(x, y, colour):
        doc.setFillColor(HexColor(colour))
        doc.rect(x, y, 12, 12, fill=1, stroke=0)

    expected = []
    ordered = sorted(
        data["enclosure_review"].items(), key=lambda pair: (pair[1]["cut_m"], pair[0])
    )
    for n, (level, floor) in enumerate(ordered, 1):
        walls = [sh.from_wkt(item["wkt"]) for item in floor["walls"]]
        shapes = [(cell, sh.from_wkt(cell["wkt"])) for cell in floor["cells"]]
        windows = [(item, sh.from_wkt(item["wkt"])) for item in floor["openings"]]
        low, bottom, right, top = sh.total_bounds([*walls, *[p for _, p in windows]])
        if (
            not all(map(math.isfinite, (low, bottom, right, top)))
            or right <= low
            or top <= bottom
        ):
            raise ValueError("Cannot draw an empty IFC section")
        factor = min(817 / (right - low), 573 / (top - bottom))

        def project(x, y):
            return (
                473 + factor * (x - (low + right) / 2),
                432 + factor * (y - (bottom + top) / 2),
            )

        def draw(g, fill):
            for p in sh.get_parts(g):
                path = doc.beginPath()
                for ring in (p.exterior, *p.interiors):
                    path.moveTo(*project(*ring.coords[0]))
                    for point in ring.coords[1:]:
                        path.lineTo(*project(*point))
                    path.close()
                doc.setFillColor(HexColor(fill))
                doc.drawPath(path, stroke=0, fill=1, fillMode=0)

        text(40, 795, "ARCHITECTURAL SURVEY    /    HORIZONTAL SECTION", 11, True, teal)
        text(940, 795, "REVIEW ONLY", 11, True, gold)
        line(40, 779, 1149, 779)
        title = f"{level}    /    Cut at {floor['cut_m']:+.3f} m"
        expected.append(title)
        text(40, 745, title, 22, True)
        text(939, 748, f"SECTION    {n:02d}    /    {len(ordered):02d}", 11, True)
        line(911, 100, 911, 722, "#ADC1C8")
        paired = [
            row
            for row in data.get("paired_openings", {}).get(level, [])
            if row["status"] == "aligned"
        ]
        for row, p in shapes:
            fill = "#CAEBE6" if row["doors"] else "#F5E3C4"
            if "coordination" in row:
                fill = (
                    "#CAEBE6"
                    if row["coordination"]["status"] == "needs_use"
                    else "#F5E3C4"
                )
            if row.get("coordination", {}).get("status") == "needs_group":
                fill = "#BBDEF8"
            if row.get("vertical", {}).get("status") == "review":
                fill = "#E5D9F7"
            draw(p, fill)
        for p in walls:
            draw(p, ink)
        for item, p in windows:
            draw(
                p,
                "#C05B1D"
                if not item["adjacent"]
                else "#148379"
                if item["kind"] == "DOOR"
                else "#609FD3",
            )
        for pair in paired:
            space = sh.from_wkt(pair["wkt"])
            draw(space, "#FFFFFF")
            corners = [project(*p) for p in space.exterior.coords]
            for j in (0, 1):
                line(*corners[j], *corners[j + 2], gold, 1.2)
        hidden = 0
        for cell, p in shapes:
            label = cell["id"].split("-")[-1]
            if min(p.bounds[2] - p.bounds[0], p.bounds[3] - p.bounds[1]) * factor < 8:
                hidden += 1
                continue
            circle = sh.maximum_inscribed_circle(p, tolerance=min(0.02, 0.25 / factor))
            x, y = project(*circle.coords[0])
            size = min(10, circle.length * factor / 1.5)
            if size < 7:
                hidden += 1
                continue
            text(
                x - doc.stringWidth(label, "Helvetica-Bold", size) / 2,
                y - 0.35 * size,
                label,
                size,
                True,
            )
        distance = 10 ** math.floor(math.log10(145 / factor))
        span = distance * factor
        line(54, 113, 54 + span, 113, ink, 2)
        for x in (54, 54 + span):
            line(x, 110, x, 117)
        text(64 + span, 110, f"{distance:g} m", 10, True)
        text(839, 110, "+Y up", 10, True)
        for idx, (label, val) in enumerate(
            [
                ("Enclosed cells", len(shapes)),
                ("With door contact", floor["door_linked"]),
                ("Labels omitted for fit", hidden),
                ("Section holds", len(floor["pending"])),
            ]
        ):
            y = 686 - idx * 33
            text(940, y, label, 11)
            text(1116, y, val, 11, True)
        if "vertical_review" in data:
            bounded = sum(c["vertical"]["status"] == "bounded" for c, _ in shapes)
            limited = sum(c["vertical"]["status"] == "limited" for c, _ in shapes)
            if limited:
                text(940, 554, "Bounded / ceiling limited", 11)
                text(1116, 554, f"{bounded} / {limited}", 11, True)
            else:
                text(940, 554, "Floor and soffit found", 11)
                text(1116, 554, bounded, 11, True)
        line(940, 539, 1149, 539)
        for idx, (shade, label) in enumerate(
            [
                (ink, "Cut wall"),
                (
                    "#CAEBE6",
                    "Needs project use"
                    if "vertical_review" in data
                    else "Cell with door contact",
                ),
                (
                    "#F5E3C4",
                    "Check plan and openings"
                    if "vertical_review" in data
                    else "Other enclosed region",
                ),
                ("#148379", "Hosted door opening"),
                ("#609FD3", "Hosted window opening"),
                ("#C05B1D", "Unresolved incidence"),
                *(
                    [("#E5D9F7", "Check floor or soffit")]
                    if "vertical_review" in data
                    else []
                ),
                *([("#BBDEF8", "Select together at X")] if paired else []),
            ]
        ):
            y = 517 - idx * 27
            square(940, y, shade)
            text(962, y + 2, label)
        text(940, 314, "Before assigning a use", 13, True, teal)
        if any(c.get("vertical", {}).get("status") == "limited" for c, _ in shapes):
            text(940, 115, "Ceiling surfaces restrict service height.", 10, True, gold)
            text(940, 99, "Confirm thickness and supports.", 10, False, secondary)
        for idx, s in enumerate(
            [
                "Check the plans and vertical sections.",
                "X marks paired wall cuts. Keep clear."
                if paired
                else "A cell may be a shaft or void.",
                "A door contact cannot confirm access",
                "or an air transfer path.",
                "",
                "Verify all heights, external openings,",
                "missing inserts and room boundaries.",
                "",
                "See survey.json for cell IDs, opening",
                "references and height evidence.",
            ]
        ):
            text(940, 289 - idx * 16, s, 10, False, secondary)
        line(40, 85, 1149, 85)
        text(40, 60, "IFC SHA-256    " + data["ifc_sha256"], 9, True)
        text(
            40,
            39,
            "Single section in model coordinates. The architectural source is unchanged. No rooms, clear heights or design duties have been assigned.",
            10,
            False,
            secondary,
        )
        doc.showPage()
    doc.save()
    pages = PdfReader(destination).pages
    if len(pages) != len(expected) or any(
        " ".join(title.split()) not in " ".join(p.extract_text().split())
        or data["ifc_sha256"] not in p.extract_text()
        for p, title in zip(pages, expected, strict=True)
    ):
        raise ValueError("Incomplete enclosure review plates")
    return dict(
        section_review=str(Path(destination)),
        section_pages=len(pages),
        section_pdf_sha256=file_hash(destination),
    )
