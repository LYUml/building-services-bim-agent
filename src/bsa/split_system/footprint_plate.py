"""Draw the two readings in one IFC frame for area and elevation review."""

from textwrap import shorten

import shapely as sh


def generate(data, destination):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.pdfgen.canvas import Canvas
    from pypdf import PdfReader
    from bsa.source_refs import file_hash

    rows = sorted(data["area_review"].items(), key=lambda r: r[1]["step"])
    pages = (len(rows) + 3) // 4
    canvas = Canvas(str(destination), pagesize=landscape(A3))
    canvas.setTitle("IFC space outline comparison")
    ink, light, teal, rust = "#12344A", "#D5E1E6", "#006F69", "#B84D1B"

    def text(x, y, s, size=11, bold=False, colour=ink):
        canvas.setFillColor(HexColor(colour))
        canvas.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        canvas.drawString(x, y, s)

    def plot(x, y, row):
        shapes = [
            (sh.from_wkt(row[k]), colour)
            for k, colour in (("wkt", teal), ("body_wkt", rust))
            if k in row
        ]
        if not shapes:
            text(x + 18, y + 148, "No closed curve available", 12, True, rust)
            return
        left, low, right, high = sh.total_bounds([p for p, _ in shapes])
        factor = min(254 / (right - left), 185 / (high - low))

        def xy(a, b):
            return x + 154 + (a - (left + right) / 2) * factor, y + 151 + (
                b - (low + high) / 2
            ) * factor

        canvas.saveState()
        for shape, colour in shapes:
            path = canvas.beginPath()
            for p in sh.get_parts(shape):
                for line in (p.exterior, *p.interiors):
                    path.moveTo(*xy(*line.coords[0]))
                    for coord in line.coords[1:]:
                        path.lineTo(*xy(*coord))
                    path.close()
            canvas.setStrokeColor(HexColor(colour))
            if colour == teal:
                canvas.setFillColor(HexColor("#DCF3EF"))
                canvas.setLineWidth(2)
            else:
                canvas.setDash(5, 3)
                canvas.setLineWidth(1.5)
            canvas.drawPath(path, fillMode=0, fill=int(colour == teal), stroke=1)
        canvas.restoreState()

    def value(q):
        return f"{q:,.4f}" if q is not None else "Unavailable"

    def quantity(row, k):
        values = row["quantities"].get(k, [])
        return (
            "Multiple"
            if len(values) > 1
            else value(values[0]["m2"] if values else None)
        )

    for page in range(pages):
        text(39, 796, "ARCHITECTURE     /     IFC SPACE SURVEY", 11, True, teal)
        text(
            959,
            796,
            f"REVIEW ONLY      {page + 1:02d}    /    {pages:02d}",
            11,
            True,
            rust,
        )
        text(39, 754, "Room areas and body extents", 25, True)
        text(546, 759, "Solid    /    IFC FootPrint", 13, True, teal)
        text(772, 759, "Dashed    /    Body at mid-height", 13, True, rust)
        text(
            39,
            724,
            "Outlines share coordinates and scale within each panel. Area agreement alone cannot verify room boundaries, clear height or the load calculation.",
            12,
        )
        for i, (guid, row) in enumerate(rows[4 * page : 4 * page + 4]):
            x = 39 + (i % 2) * 567
            y = 392 - (i // 2) * 325
            canvas.setLineWidth(1)
            canvas.setStrokeColor(HexColor(light))
            canvas.rect(x, y, 548, 308)
            label = shorten(
                " ".join(str(row.get("label") or "Space").split())
                .encode("latin-1", "replace")
                .decode("latin-1"),
                width=22,
                placeholder="...",
            )
            text(x + 17, y + 275, f"#{row['step']}     {label}", 14, True)
            text(x + 312, y + 275, guid, 10)
            plot(x, y, row)
            for j, (name, n) in enumerate(
                [
                    ("Body cut", value(row.get("body_m2"))),
                    ("Plan", value(row.get("plan_m2"))),
                    ("Gross", quantity(row, "GrossFloorArea")),
                    ("Net", quantity(row, "NetFloorArea")),
                    ("Area difference*", value(row.get("symmetric_difference_m2"))),
                ]
            ):
                colour = [rust, teal, ink, ink, ink][j]
                text(x + 312, y + 237 - j * 22, name, 11, False, colour)
                text(x + 422, y + 237 - j * 22, n, 11, True, colour)
            if "plane_m" in row:
                text(x + 312, y + 114, "Plan level    %+.3f m" % row["plane_m"])
            if "extent_m" in row:
                text(x + 312, y + 92, "Body extent    %.3f m" % row["extent_m"])
            heights = row.get("heights", [])
            if len(heights) == 1:
                colour = rust if abs(row.get("height_difference_m", 0)) > 1e-6 else ink
                text(
                    x + 312,
                    y + 70,
                    "IFC height    %.3f m" % heights[0]["m"],
                    11,
                    False,
                    colour,
                )
            matches = row.get("matches", [])
            summary = " and ".join(k.replace("FloorArea", "").lower() for k in matches)
            text(
                x + 17,
                y + 20,
                "Plan agrees with " + summary + " area. Check the vertical section."
                if summary
                else "Plan area unconfirmed. Check quantity basis and geometry.",
                11,
                True,
                teal if summary else rust,
            )
        text(
            39,
            39,
            "* Areas in m2. Difference is the area in exactly one of the two outlines.",
            10,
        )
        text(498, 39, "IFC SHA-256    " + data["ifc_sha256"], 9)
        canvas.showPage()
    canvas.save()
    doc = PdfReader(destination)
    content = " ".join(p.extract_text() for p in doc.pages)
    if len(doc.pages) != pages or any(guid not in content for guid, _ in rows):
        raise ValueError("Missing comparison panel")
    return dict(
        area_plot=str(destination),
        area_pages=pages,
        area_plot_sha256=file_hash(destination),
    )
