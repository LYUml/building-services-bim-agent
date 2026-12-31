"""A3 vector proof with explicit discipline colours. Native plotting is a separate check."""

from io import BytesIO
from math import atan2, degrees, dist, hypot

from .canvas import dimension_text


def _dimension(canvas, a, b, distance, height, label):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = hypot(dx, dy)
    canvas.saveState()
    canvas.translate(*a)
    canvas.rotate(degrees(atan2(dy, dx)))
    sign = 1 if distance > 0 else -1
    for x in (0, length):
        canvas.line(x, sign * 0.8, x, distance + sign * 1.5)
        canvas.line(x - 0.95, distance - 0.95, x + 0.95, distance + 0.95)
    canvas.line(-1.4, distance, length + 1.4, distance)
    canvas.setFont("Helvetica", height / 0.718)
    canvas.drawCentredString(length / 2, distance + 1.35, label)
    canvas.restoreState()


def render(spec, layers):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.units import mm
    from reportlab.pdfgen.canvas import Canvas

    data = BytesIO()
    c = Canvas(data, pagesize=(420 * mm, 297 * mm), invariant=1, pageCompression=1)
    c.setTitle(spec["sheet"]["number"] + " - " + spec["sheet"]["title"])
    c.setAuthor("Building Services Agent")
    c.scale(mm, mm)
    c.setLineJoin(1)
    c.setLineCap(1)
    scale = spec["sheet"]["scale"]
    x0, y0, *_ = spec["sheet"]["window"]

    def paper(p):
        return ((p[0] - x0) / scale, (p[1] - y0) / scale)

    for item in spec["entities"]:
        colour = layers[item["layer"]][2]
        weight = spec["layers"][item["layer"]]["lineweight"]
        c.setStrokeColor(HexColor(colour))
        c.setFillColor(HexColor(colour))
        c.setLineWidth(weight / 100)
        kind = item["kind"]
        if kind == "line":
            c.line(*paper(item["start"]), *paper(item["end"]))
        elif kind == "polyline":
            path = c.beginPath()
            path.moveTo(*paper(item["points"][0]))
            for p in item["points"][1:]:
                path.lineTo(*paper(p))
            if item["closed"]:
                path.close()
            c.drawPath(path)
        elif kind == "circle":
            c.circle(*paper(item["center"]), item["radius"] / scale)
        elif kind == "text":
            c.setFont(
                "Helvetica-Bold" if item.get("emphasis") else "Helvetica", item["height"] / scale / 0.718
            )
            c.drawString(*paper(item["insert"]), item["text"])
        elif kind == "dimension":
            _dimension(
                c,
                paper(item["p1"]),
                paper(item["p2"]),
                item["distance"] / scale,
                item["text_height"] / scale,
                dimension_text(item),
            )
        else:
            raise ValueError("Unsupported entity in plan renderer: " + kind)
    c.showPage()
    c.save()
    return data.getvalue()


def inspect(path, reference, spec, placements):
    from ..pdf_geometry import read_sheet
    from .linework import measure
    from .proof import inspect_text

    page, size = read_sheet(path)
    if page.cropbox != page.mediabox or tuple(page.mediabox.lower_left) != (0, 0):
        raise ValueError("Cropped or displaced A3 review sheet")
    segments, paths, radii = measure(page, spec)
    a, b = reference
    errors = [max(dist(a, start), dist(b, end)) for start, end in segments]
    if dist(size, (420, 297)) > 0.01 or not errors or min(errors) > 0.01:
        raise ValueError("Printed A3 scale reference or media box verification failed")
    start, end = segments[errors.index(min(errors))]
    return dict(
        paper_mm=size,
        scale_denominator=spec["sheet"]["scale"],
        text=inspect_text(page, spec, paths, placements, radii=radii),
        reference_expected_mm=dist(a, b),
        reference_measured_mm=dist(start, end),
        reference_endpoint_error_mm=min(errors),
        scope="Vector PDF paper and reference measurement. Native AutoCAD plotting and issuance are separate.",
    )
