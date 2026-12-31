"""Check native Arial text and dimension values against embedded PDF glyphs."""

from io import BytesIO
from math import cos, dist, hypot, isfinite, radians, sin

from .cad_path_checks import enters
from .drawing_readback import dimension_caption


TEXT_OPS = frozenset(b"q Q BT ET Tf Tm Tj Tz Tr Tc Tw Ts Td TD T* TJ".split()) | {b"'", b'"'}
_FACES = {"BSA_BODY": "ArialMT", "BSA_HEADING": "Arial-BoldMT"}


class _Unsupported(Exception):
    """The plot uses a different text encoding or layout convention."""


def _runs(ops):
    """AutoCAD sets an absolute text matrix for each horizontal-writing string."""
    from pypdf import Transformation

    font = tm = None
    stack = []
    active = False
    for args, op, matrix, clip in ops:
        if op == b"q":
            stack.append(font)
        elif op == b"Q":
            font = stack.pop()
        elif op == b"Tf":
            font = args
        elif op in (b"BT", b"ET"):
            active, tm = op == b"BT", None
        elif op == b"Tm":
            tm = Transformation(tuple(map(float, args)))
        elif op == b"Tj":
            if not active or tm is None or font is None:
                raise _Unsupported("relative_text")
            yield font, args[0].original_bytes, tm.transform(matrix).ctm, clip
            tm = None
        elif op == b"Tr" and args[0] >= 3:
            raise ValueError("Hidden or clipping PDF text")
        elif op in (b"Tz", b"Tr", b"Tc", b"Tw", b"Ts"):
            if args[0] != (100 if op == b"Tz" else 0):
                raise _Unsupported("text_transform")
        else:
            raise _Unsupported("text_layout")


def _font(resource):
    """Map the source characters to the actual embedded glyph IDs and PDF advances."""
    from fontTools.ttLib import TTFont

    face = str(resource.get("/BaseFont", "")).removeprefix("/")
    if (face not in _FACES.values() or resource.get("/Subtype") != "/Type0"
            or resource.get("/Encoding") != "/Identity-H"):
        raise _Unsupported("font")
    child = resource["/DescendantFonts"][0].get_object()
    desc = child["/FontDescriptor"]
    if (child.get("/Subtype") != "/CIDFontType2" or child.get("/CIDToGIDMap", "/Identity") != "/Identity"
            or "/FontFile2" not in desc or "/W" not in child):
        raise _Unsupported("glyph_mapping")
    widths = {}
    values = iter(child["/W"])
    for start in values:
        group = next(values, None)
        if not isinstance(group, list):
            raise _Unsupported("width_table")
        widths.update((start + i, float(w) / 1000) for i, w in enumerate(group))
    glyphs = {}
    with TTFont(BytesIO(desc["/FontFile2"].get_data())) as font:
        if font["name"].getDebugName(6) != face:
            raise _Unsupported("substitute_font")
        em = font["head"].unitsPerEm
        cap = font["OS/2"].sCapHeight / em
        for code, name in font.getBestCmap().items():
            gid = font.getGlyphID(name)
            if gid not in widths:
                continue
            glyph = font["glyf"][name]
            bounds = None
            if glyph.numberOfContours:
                bounds = tuple(v / em for v in (glyph.xMin, glyph.yMin, glyph.xMax, glyph.yMax))
            if not isfinite(widths[gid]) or abs(widths[gid] - font["hmtx"][name][0] / em) > 0.001:
                raise ValueError("PDF label advance differs from embedded Arial")
            glyphs[chr(code)] = gid.to_bytes(2, "big"), widths[gid], bounds
    return face, cap, glyphs


def _bounds(boxes):
    x, y, u, v = zip(*boxes)
    return min(x), min(y), max(u), max(v)


def _dot(point, axis):
    return point[0] * axis[0] + point[1] * axis[1]


class _Glyph:
    """Keep the font rectangle in its printed orientation even for oblique dimensions."""

    __slots__ = ("corners", "axes", "bounds")

    def __init__(self, origin, across, up, axes):
        x, y = origin
        u, v = across
        w, z = up
        self.corners = (origin, (x + u, y + v), (x + w, y + z), (x + u + w, y + v + z))
        self.axes = axes
        xs, ys = zip(*self.corners)
        self.bounds = (min(xs), min(ys), max(xs), max(ys))

    def span(self, axis):
        values = [_dot(p, axis) for p in self.corners]
        return min(values), max(values)

    def overlaps(self, other):
        if not _overlap(self.bounds, other.bounds):
            return False
        # A separating edge normal on either rectangle proves the glyphs are apart.
        for axis in self.axes + other.axes:
            lo, hi = self.span(axis)
            start, end = other.span(axis)
            if min(hi, end) - max(lo, start) <= 0.01:
                return False
        return True

    def crossed(self, a, b):
        if not enters(a, b, self.bounds):
            return False
        u, v = self.axes
        if (not u[1] and not v[0]) or (not u[0] and not v[1]):
            return True
        x, right = self.span(u)
        y, top = self.span(v)
        return enters((_dot(a, u), _dot(a, v)), (_dot(b, u), _dot(b, v)), (x, y, right, top))


def _label(entity, run, fonts, project, scale):
    (key, size), raw, transform, clip = run
    face, cap, glyphs = fonts[key]
    t = entity.dxf
    ref = (entity.get_xdata("BSA_DRAWING")[0].value if entity.has_xdata("BSA_DRAWING")
           else f"{t.layer}/{t.handle}")
    centred = entity.dxftype() == "DIMENSION"
    if centred:
        label = dimension_caption(entity)
        value, style = label.text, label.dxf.style
        expected = label.dxf.char_height * scale
        angle = radians(label.get_rotation())
        origin = project(t.text_midpoint)
    else:
        value, style = t.text, t.style
        expected = t.height * scale
        angle = radians(t.rotation)
        origin = project(t.insert)
    if face != _FACES.get(style) or size <= 0 or not all(isfinite(v) for v in (*transform, size)):
        raise ValueError(f"Changed PDF label font or transform at {ref}")
    a, b, c, d, x, y = transform
    a, b, c, d = (v * size for v in (a, b, c, d))
    h = hypot(a, b) * cap
    # Allow the native plotter's point rounding in paper mm and compare cap vectors.
    if (a * d <= b * c or hypot(a - d, b + c) > 1e-4
            or dist((a * cap, b * cap), (expected * cos(angle), expected * sin(angle))) > 0.02):
        raise ValueError(f"Moved, rotated or resized PDF label at {ref}")
    if len(raw) != 2 * len(value) or not raw:
        raise ValueError(f"Changed PDF label at {ref}")
    width, height = hypot(a, b), hypot(c, d)
    axes = ((d / height, -c / height), (-b / width, a / width))
    boxes = []
    offset = 0.0
    left, right = float("inf"), float("-inf")
    for i, char in enumerate(value):
        if char not in glyphs or glyphs[char][0] != raw[2*i:2*i+2]:
            raise ValueError(f"Changed PDF label at {ref}")
        _, advance, box = glyphs[char]
        if box is not None:
            x0, y0, x1, y1 = box
            left, right = min(left, offset + x0), max(right, offset + x1)
            corner = x + a * (offset + x0) + c * y0, y + b * (offset + x0) + d * y0
            boxes.append(_Glyph(corner, (a * (x1 - x0), b * (x1 - x0)),
                                (c * (y1 - y0), d * (y1 - y0)), axes))
        elif not char.isspace():
            raise ValueError(f"Empty PDF glyph at {ref}")
        offset += advance
    if not boxes:
        raise ValueError(f"Empty PDF label at {ref}")
    if centred:
        # Native dimensions centre the visible digits. The side bearings of
        # e.g. a leading 1 can differ from those of the last digit.
        x += (a * (left + right) + c * cap) / 2
        y += (b * (left + right) + d * cap) / 2
    if dist((x, y), origin) > 0.2:
        raise ValueError(f"Moved, rotated or resized PDF label at {ref}")
    bounds = _bounds(box.bounds for box in boxes)
    if clip is None:
        raise _Unsupported("unchecked_clip")
    if not _inside(bounds, clip):
        raise ValueError(f"Clipped PDF label at {ref}")
    return ref, h, bounds, boxes


def _inside(box, frame):
    return (box[0] >= frame[0] - 1e-7 and box[1] >= frame[1] - 1e-7
            and box[2] <= frame[2] + 1e-7 and box[3] <= frame[3] + 1e-7)


def _overlap(a, b):
    return (min(a[2], b[2]) - max(a[0], b[0]) > 0.01
            and min(a[3], b[3]) - max(a[1], b[1]) > 0.01)


def _issues(labels, segments, frame):
    """A glyph box includes empty corners. Intersections call for visual review."""
    labels.sort(key=lambda row: row[2][1])
    for i, (ref, _, bounds, boxes) in enumerate(labels):
        if not _inside(bounds, frame):
            raise ValueError(f"PDF label outside sheet frame at {ref}")
        for j in range(i + 1, len(labels)):
            other, _, area, glyphs = labels[j]
            if area[1] >= bounds[3]:
                break
            if _overlap(bounds, area) and any(a.overlaps(b) for a in boxes for b in glyphs):
                yield dict(reason="overlapping_glyph_boxes", entities=[ref, other])
        for a, b in segments:
            if (max(a[0], b[0]) < bounds[0] or min(a[0], b[0]) > bounds[2]
                    or max(a[1], b[1]) < bounds[1] or min(a[1], b[1]) > bounds[3]):
                continue
            if any(box.crossed(a, b) for box in boxes):
                yield dict(reason="stroke_through_glyph_box", entities=[ref])
                break


def inspect(document, sheet, page, project, scale, segments, text_ops):
    """Match the printed strings in drawing order, including dimension captions."""
    model = document.modelspace()
    expected = [e for e in model if e.dxftype() in ("TEXT", "DIMENSION")]
    try:
        if sheet.get("typeface") != "sans" or any(
            e.dxf.style not in _FACES for e in expected if e.dxftype() == "TEXT"
        ):
            raise _Unsupported("font")
        if not expected:
            raise _Unsupported("no_text")
        if any(e.dxftype() == "TEXT" for block in model.query("INSERT") for e in block.virtual_entities()):
            raise _Unsupported("block_text")
        runs = list(_runs(text_ops))
        if len(runs) != len(expected):
            raise ValueError("Missing or additional PDF labels")
        fonts = {name: _font(page["/Resources"]["/Font"][name]) for name in {r[0][0] for r in runs}}
        labels = [_label(e, run, fonts, project, scale) for e, run in zip(expected, runs, strict=True)]
        border = next((e for e in model.query("LWPOLYLINE") if e.dxf.layer == "BSA_DOC_FRAME"), None)
        if border is None:
            raise _Unsupported("missing_frame")
        xs, ys = zip(*(project(p) for p in border.get_points("xy")))
        issues = list(_issues(labels, segments, (min(xs), min(ys), max(xs), max(ys))))
    except _Unsupported as exc:
        return dict(status="pending", labels=0, minimum_cap_mm=None, issues=[dict(reason=str(exc))])
    return dict(status="review" if issues else "pass", labels=len(labels),
                minimum_cap_mm=round(min(label[1] for label in labels), 4), issues=issues)
