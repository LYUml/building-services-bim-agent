"""Measure stroked PDF paths in paper millimetres, independently of a CAD host."""

from math import dist, hypot
from typing import NamedTuple

from .project_inputs import ProjectError

MM = 25.4 / 72


class Stroke(NamedTuple):
    """Two endpoints for a line, four control points for a cubic curve."""

    points: tuple
    width: float


def read_sheet(path):
    from pypdf import PdfReader

    reader = PdfReader(path)
    if len(reader.pages) != 1:
        raise ProjectError("single sheet expected")
    page = reader.pages[0]
    if page.rotation or page.user_unit != 1:
        raise ProjectError("unsupported PDF page rotation/unit")
    size = [float(page.mediabox.width) * MM, float(page.mediabox.height) * MM]
    return page, size


def _clip_rectangle(paths, previous):
    """Intersect the AutoCAD plot window with any enclosing page clip."""
    if (len(paths) != 4 or any(len(edge) != 2 for edge in paths)
            or any(paths[i - 1][-1] != edge[0] for i, edge in enumerate(paths))):
        raise ProjectError("Expected rectangular PDF plot clipping")
    corners = {edge[0] for edge in paths}
    xs, ys = (set(values) for values in zip(*corners))
    if (len(corners) != 4 or len(xs) != 2 or len(ys) != 2
            or any(a[0] != b[0] and a[1] != b[1] for a, b in paths)):
        raise ProjectError("Expected rectangular PDF plot clipping")
    x0, y0, x1, y1 = previous
    return max(x0, min(xs)), max(y0, min(ys)), min(x1, max(xs)), min(y1, max(ys))


def strokes(page, *, supported=None, require_visible=False, observe=None):
    """Commit paths only at a stroke operator. A clipping path alone prints no ink.

    An observer sees the active paper transform and clip before each operation.
    """
    from pypdf import Transformation

    matrix = Transformation().scale(MM, MM)
    width = 1.0
    clip = tuple(float(v) * MM for v in page.cropbox) if require_visible else None
    stack, paths = [], []
    current = start = None
    stream = page.get_contents()
    if stream is None:
        return
    for args, op in stream.operations:
        if supported is not None and op not in supported:
            raise ProjectError(f"Unsupported review PDF operator: {op!r}")
        if observe is not None:
            observe(args, op, matrix, clip)
        if clip is not None and op in (b"W", b"W*"):
            clip = _clip_rectangle(paths, clip)
        if op == b"q":
            stack.append((matrix, width, clip))
        elif op == b"Q":
            if not stack:
                raise ProjectError("Unmatched PDF graphics state")
            matrix, width, clip = stack.pop()
        elif op == b"cm":
            matrix = Transformation(tuple(map(float, args))).transform(matrix)
        elif op == b"w":
            width = float(args[0])
        elif op == b"m":
            current = start = matrix.apply_on(tuple(args))
        elif op == b"l":
            target = matrix.apply_on(tuple(args))
            paths.append((current, target))
            current = target
        elif op in (b"c", b"v", b"y"):
            points = [matrix.apply_on(tuple(args[i:i + 2])) for i in range(0, len(args), 2)]
            if op == b"v":
                points.insert(0, current)
            elif op == b"y":
                points.append(points[-1])
            paths.append((current, *points))
            current = points[-1]
        elif op == b"re":
            x, y, w, h = map(float, args)
            corners = [matrix.apply_on(p) for p in ((x, y), (x + w, y), (x + w, y + h), (x, y + h))]
            paths.extend(zip(corners, corners[1:] + corners[:1]))
            current = start = corners[0]
        elif op in (b"h", b"s", b"b", b"b*"):
            if current is not None and start is not None and current != start:
                paths.append((current, start))
            current = start
        if op in (b"S", b"s", b"B", b"B*", b"b", b"b*"):
            if supported is not None:
                a, b, c, d = matrix.ctm[:4]
                if hypot(a - d, b + c) > 1e-5:
                    raise ProjectError("Distorted stroke in the review PDF")
            paper_width = width * hypot(*matrix.ctm[:2])
            for path in paths:
                if clip is not None:
                    # In printed coordinates a clipped centreline provides no
                    # evidence, even if it is near the nominal CAD position.
                    x0, y0, x1, y1 = clip
                    if any(not (x0 - 1e-7 <= x <= x1 + 1e-7 and y0 - 1e-7 <= y <= y1 + 1e-7)
                           for x, y in path):
                        raise ProjectError("PDF plot clip hides drawing geometry")
                yield Stroke(path, paper_width)
        elif op not in (b"n", b"f", b"f*", b"F"):
            continue
        paths.clear()
        current = start = None
    if stack:
        raise ProjectError("Unmatched PDF graphics state")


def pdf_lines(path):
    """Only straight stroked edges can be native plot scale references."""
    page, size = read_sheet(path)
    return size, [(list(s.points[0]), list(s.points[1])) for s in strokes(page) if len(s.points) == 2]


def paper_projection(paper, window, scale):
    """Map drawing coordinates to a centred paper window in millimetres."""
    x0, y0, x1, y1 = window
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2

    def project(p):
        return (paper[0] / 2 + (p[0] - cx) * scale, paper[1] / 2 + (p[1] - cy) * scale)

    return project


def measure_reference(lines, a, b, tolerance):
    """Check the endpoints and length independently, allowing either pen direction."""
    expected = dist(a, b)
    for x, y in lines:
        error = min(max(dist(a, x), dist(b, y)), max(dist(a, y), dist(b, x)))
        if error <= tolerance and abs(dist(x, y) - expected) <= tolerance:
            return dict(reference_expected_mm=expected, reference_measured_mm=dist(x, y))
    raise ProjectError('PDF reference position/physical scale mismatch')
