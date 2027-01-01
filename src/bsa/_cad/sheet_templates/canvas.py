"""Place common sheet primitives in model coordinates with dimensions in paper mm."""

from dataclasses import dataclass
from math import dist

from .register import printable


def dimension_text(item):
    """Use measured model endpoints and the same printed precision as DIMDEC."""
    places = item.get("decimals", 2)
    value = f"{dist(item['p1'], item['p2']):.{places}f}"
    return value.rstrip("0").rstrip(".") if places else value


def text_width(value, h, bold=False):
    from reportlab.pdfbase.pdfmetrics import stringWidth

    return stringWidth(value, "Helvetica-Bold" if bold else "Helvetica", h / 0.718)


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


class Sheet:
    def __init__(self, frame, identity, brief_hash, layers):
        self.layers = layers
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

    def line(self, a, b, layer="BSA-GRID", source=None, *, classification="given"):
        if a != b:
            return self._add(
                "line",
                layer,
                source,
                classification=classification,
                start=self.frame.model(a),
                end=self.frame.model(b),
            )

    def path(self, points, layer, source=None, *, closed=False, classification="given"):
        return self._add(
            "polyline",
            layer,
            source,
            classification=classification,
            points=[self.frame.model(p) for p in points],
            closed=closed,
        )

    def circle(self, centre, radius, layer, source=None, *, classification="given"):
        return self._add(
            "circle",
            layer,
            source,
            classification=classification,
            center=self.frame.model(centre),
            radius=radius * self.frame.scale,
        )

    def text(
        self,
        x,
        y,
        value,
        h=2.25,
        layer="BSA-INK",
        source=None,
        *,
        bold=False,
        align="left",
        target=False,
        calculated=False,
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
        if calculated and (target or not source):
            raise ValueError("Calculated sheet values need their own source")
        return self._add(
            "text",
            layer,
            self.brief_hash if target else source,
            classification="design_target" if target else "calculated" if calculated else "given",
            insert=self.frame.model((x, y)),
            height=h * self.frame.scale,
            text=value,
            rotation=0,
            **({"emphasis": "bold"} if bold else {}),
        )

    @staticmethod
    def wrap(value, width, h, *, bold=False):
        lines = []
        for word in value.split(" "):
            if text_width(word, h, bold) > width:
                raise ValueError("Word exceeds title block width: " + word[:50])
            if not lines or text_width(lines[-1] + " " + word, h, bold) > width:
                lines.append(word)
            else:
                lines[-1] += " " + word
        return lines

    def fit_text(self, x, y, value, width, h, *, minimum=2, bold=False, sizes_mm=(), **kwargs):
        if sizes_mm:
            for size in reversed(sizes_mm):
                if minimum <= size <= h and text_width(value, size, bold) <= width:
                    return self.text(x, y, value, size, bold=bold, **kwargs)
            raise ValueError("Text exceeds the selected register sizes: " + value[:50])
        size = min(h, h * width / text_width(value, h, bold))
        if size < minimum:
            raise ValueError("Text too wide for its sheet cell: " + value[:50])
        return self.text(x, y, value, size, bold=bold, **kwargs)

    def dim(self, a, b, offset, *, decimals=None, source=None, classification="given"):
        scale = self.frame.scale
        return self._add(
            "dimension",
            "M-DIM",
            source,
            classification=classification,
            p1=self.frame.model(a),
            p2=self.frame.model(b),
            distance=offset * scale,
            text_height=2.35 * scale,
            **({} if decimals is None else {"decimals": decimals}),
        )

    def spec(self, reference, title, number):
        return dict(
            schema="bsa.drawing-document/1",
            source=self.identity,
            units="mm",
            entities=self.rows,
            blocks={},
            layers={k: dict(color=c, lineweight=w) for k, (c, w, _) in self.layers.items()},
            sheet=dict(
                paper="A3",
                scale=self.frame.scale,
                window=self.frame.model((0, 0)) + self.frame.model((420, 297)),
                title=title,
                number=number,
                typeface="sans",
                reference_length=reference,
            ),
        )
