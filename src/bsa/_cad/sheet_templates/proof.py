"""Read printed PDF text matrices, then test measured text against the linework."""

from math import dist, hypot

from shapely import STRtree
from shapely.geometry import LineString, Polygon, box

MM = 25.4 / 72


def _measure(value, cm, tm, font, size):
    from reportlab.pdfbase.pdfmetrics import stringWidth

    name = str(font["/BaseFont"]).removeprefix("/")
    if name not in ("Helvetica", "Helvetica-Bold") or tuple(tm[:4]) != (1, 0, 0, 1):
        raise ValueError("Unrecognized text transform or font in the review PDF")
    a, b, c, d, e, f = cm
    x, y = tm[4:6]

    def point(u, v):
        return ((a * (x + u) + c * (y + v) + e) * MM, (b * (x + u) + d * (y + v) + f) * MM)

    width = stringWidth(value, name, size)
    # Include space for descenders, independently of the placement algorithm.
    low, high = -size * 0.207, size * 0.718
    area = Polygon([point(0, low), point(width, low), point(width, high), point(0, high)])
    return dict(text=value, base=point(0, 0), area=area, height_mm=high * MM * hypot(c, d))


def _labels(page):
    labels = []

    def visit(text, cm, tm, font, size):
        # The extraction visitor may add a leading word separator between text objects.
        value = text.strip()
        if value:
            labels.append(_measure(value, cm, tm, font, size))

    page.extract_text(visitor_text=visit)
    return labels


def _expected(spec, labels):
    scale = spec["sheet"]["scale"]
    left, bottom = spec["sheet"]["window"][:2]
    items = [e for e in spec["entities"] if e["kind"] in ("dimension", "text")]
    actual = {}
    errors = []
    if len(items) != len(labels):
        raise ValueError("Printed label count differs from the CAD content")
    for item, label in zip(items, labels, strict=True):
        if item["kind"] == "text":
            x, y = item["insert"]
            errors.append(dist(label["base"], ((x - left) / scale, (y - bottom) / scale)))
            errors.append(abs(label["height_mm"] - item["height"] / scale))
            expected = item["text"]
        else:
            expected = f"{dist(item['p1'], item['p2']):.2f}".rstrip("0").rstrip(".")
        if label["text"] != expected.strip():
            raise ValueError("Changed or missing printed text: " + expected[:64])
        actual[item["id"]] = label["area"]
    if max(errors, default=0) > 0.01:
        raise ValueError("Printed text position or height differs from the CAD content")
    return actual, max(errors, default=0)


def inspect_text(page, spec, segments, placements):
    labels = _labels(page)
    actual, error = _expected(spec, labels)
    for placement in placements:
        zone = box(*placement["bounds_mm"]).buffer(0.001)
        if not all(zone.covers(actual[i]) for i in placement["entities"]):
            raise ValueError("Label printed outside its reserved area: " + placement["text"])
    ink = STRtree([LineString(line) for line in segments if line[0] != line[1]])
    text = STRtree([label["area"] for label in labels])
    page_area = box(7, 7, 413, 290)
    for i, label in enumerate(labels):
        area = label["area"]
        if not page_area.contains(area):
            raise ValueError("Text outside the drawing border: " + label["text"])
        if any(j != i for j in text.query(area, predicate="intersects")):
            raise ValueError("Overlapping printed text: " + label["text"])
        if len(ink.query(area, predicate="intersects")):
            raise ValueError("Line through printed text: " + label["text"])
    return dict(
        strings=len(labels),
        position_or_height_error_mm=error,
        reserved_labels=len(placements),
        minimum_cap_height_mm=min(t["height_mm"] for t in labels),
        scope="PDF text boxes and printed straight segments. Curves, symbols and native font substitution need visual review.",
    )
