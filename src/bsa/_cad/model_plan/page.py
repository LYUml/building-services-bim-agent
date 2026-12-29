"""Model-space CAD entities and their exact placement on an A3 landscape sheet."""

from dataclasses import dataclass

LAYERS = {
    "BSA-INK": (7, 35, "#102E43"),
    "BSA-GRID": (8, 13, "#B6C8CE"),
    "BSA-NOTE": (8, 18, "#486675"),
    "BSA-ALERT": (1, 35, "#AA352D"),
    "A-ROOM": (8, 30, "#738893"),
    "A-VOID": (8, 18, "#71848D"),
    "A-TAG": (8, 18, "#637C87"),
    "M-SUPPLY": (5, 40, "#115E99"),
    "M-RETURN": (30, 35, "#A35521"),
    "M-SEGMENT": (4, 30, "#27768A"),
    "M-AXIS": (4, 13, "#5D93AA"),
    "M-FLEX": (4, 25, "#187F86"),
    "M-NODE": (3, 40, "#006A60"),
    "M-DIM": (7, 18, "#415964"),
    "M-LEADER": (8, 18, "#406A71"),
    "M-OPEN": (30, 30, "#BB640C"),
    "M-REVIEW": (1, 35, "#AC342C"),
}


def text_width(value, h, bold=False):
    from reportlab.pdfbase.pdfmetrics import stringWidth

    return stringWidth(value, "Helvetica-Bold" if bold else "Helvetica", h / 0.718)


def printable(value):
    """Leave Unicode and CAD escape sequences intact in the full schedule only."""
    return value.isascii() and value.isprintable() and "%%" not in value and "\\" not in value


@dataclass(frozen=True)
class Frame:
    scale: int
    left: float
    bottom: float
    bounds: tuple

    def paper(self, point):
        return ((point[0] * 1000 - self.left) / self.scale, (point[1] * 1000 - self.bottom) / self.scale)

    def model(self, point):
        return [point[0] * self.scale + self.left, point[1] * self.scale + self.bottom]


def fit(model):
    positions = [v for room in model.spaces for loop in room.loops_m for v in loop]
    levels = {round(v[2], 3) for v in positions}
    if len(levels) > 1:
        raise ValueError("Select a single storey with horizontal room boundaries for the plan")
    for e in model.elements:
        positions.extend(e.axis_m)
        if e.origin_m:
            positions.append(e.origin_m)
        positions.extend(p.origin_m for p in e.ports if p.origin_m)
    if not positions:
        raise ValueError("No positioned model geometry for plan")
    xs, ys = [[p[i] for p in positions] for i in (0, 1)]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    # Fit the actual model with reserved dimension and title margins.
    width = (x1 - x0) * 1000
    height = (y1 - y0) * 1000
    for scale in (10, 15, 20, 25, 30, 40, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500):
        if width <= scale * 250 and height <= scale * 180:
            return Frame(
                scale, (x1 + x0) * 500 - 158 * scale, (y1 + y0) * 500 - 149 * scale, (x0, y0, x1, y1)
            )
    raise ValueError("Select a smaller area for the A3 coordination plan")


class Sheet:
    def __init__(self, frame, identity, brief_hash):
        self.frame = frame
        self.identity = identity
        self.brief_hash = brief_hash
        self.rows = []

    def _add(self, kind, layer, source, *, classification="given", **fields):
        ref = "P-" + str(len(self.rows) + 1)
        self.rows.append(
            dict(
                id=ref,
                kind=kind,
                layer=layer,
                source=source or self.identity,
                classification=classification,
                **fields,
            )
        )
        return ref

    def line(self, a, b, layer="BSA-GRID", source=None):
        if a != b:
            return self._add("line", layer, source, start=self.frame.model(a), end=self.frame.model(b))

    def path(self, points, layer, source=None, *, closed=False):
        return self._add(
            "polyline", layer, source, points=[self.frame.model(p) for p in points], closed=closed
        )

    def circle(self, centre, radius, layer, source=None):
        return self._add(
            "circle", layer, source, center=self.frame.model(centre), radius=radius * self.frame.scale
        )

    def text(
        self, x, y, value, h=2.25, layer="BSA-INK", source=None, *, bold=False, align="left", target=False
    ):
        width = text_width(value, h, bold)
        if align == "center":
            x -= width / 2
        elif align == "right":
            x -= width
        if not value or not printable(value) or x < 7 or x + width > 413 or y < 7 or y + h > 290:
            raise ValueError("Text does not fit the PDF review sheet: " + str(value)[:100])
        if target and not self.brief_hash:
            raise ValueError("Design targets require a separate duty schedule")
        return self._add(
            "text",
            layer,
            self.brief_hash if target else source,
            classification="design_target" if target else "given",
            insert=self.frame.model((x, y)),
            height=h * self.frame.scale,
            text=value,
            rotation=0,
            **({"emphasis": "bold"} if bold else {}),
        )

    def dim(self, a, b, offset):
        scale = self.frame.scale
        return self._add(
            "dimension",
            "M-DIM",
            None,
            p1=self.frame.model(a),
            p2=self.frame.model(b),
            distance=offset * scale,
            text_height=2.35 * scale,
        )

    def spec(self, reference):
        return dict(
            schema="bsa.drawing-document/1",
            source=self.identity,
            units="mm",
            entities=self.rows,
            blocks={},
            layers={k: dict(color=c, lineweight=w) for k, (c, w, _) in LAYERS.items()},
            sheet=dict(
                paper="A3",
                scale=self.frame.scale,
                window=self.frame.model((0, 0)) + self.frame.model((420, 297)),
                title="Air distribution",
                number="M-01",
                typeface="sans",
                reference_length=reference,
            ),
        )
