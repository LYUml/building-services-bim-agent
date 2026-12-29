"""Portable vector proof of an A3 model plan. Never a native DWG plot."""

from io import BytesIO
from math import atan2, degrees, dist, hypot

from .page import LAYERS


def _dimension(canvas, a, b, distance, height, scale):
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
    label = f"{length * scale:.2f}".rstrip("0").rstrip(".")
    canvas.drawCentredString(length / 2, distance + 1.35, label)
    canvas.restoreState()


def render(spec):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.units import mm
    from reportlab.pdfgen.canvas import Canvas

    data = BytesIO()
    c = Canvas(data, pagesize=(420 * mm, 297 * mm), invariant=1, pageCompression=1)
    c.setTitle("Air distribution | Model coordination plan")
    c.setAuthor("Building Services Agent")
    c.scale(mm, mm)
    c.setLineJoin(1)
    c.setLineCap(1)
    scale = spec["sheet"]["scale"]
    x0, y0, *_ = spec["sheet"]["window"]

    def paper(p):
        return ((p[0] - x0) / scale, (p[1] - y0) / scale)

    for item in spec["entities"]:
        _, weight, colour = LAYERS[item["layer"]]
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
                scale,
            )
        else:
            raise ValueError("Unsupported entity in plan renderer: " + kind)
    c.showPage()
    c.save()
    return data.getvalue()


def inspect(path, reference, scale):
    from pypdf import PdfReader

    from ..cad_sheet import pdf_lines

    size, segments = pdf_lines(path)
    a, b = reference
    errors = [max(dist(a, start), dist(b, end)) for start, end in segments]
    if dist(size, (420, 297)) > 0.01 or not errors or min(errors) > 0.01:
        raise ValueError("Printed A3 scale reference or media box verification failed")
    start, end = segments[errors.index(min(errors))]
    extracted = PdfReader(path).pages[0].extract_text()
    if not all(label in extracted for label in ("Air distribution", "Model coordination", "M-01")):
        raise ValueError("Missing plan title or sheet identification")
    return dict(
        paper_mm=size,
        scale_denominator=scale,
        reference_expected_mm=dist(a, b),
        reference_measured_mm=dist(start, end),
        reference_endpoint_error_mm=min(errors),
        scope="Vector PDF paper and reference measurement. Native AutoCAD plotting and issuance are separate.",
    )
