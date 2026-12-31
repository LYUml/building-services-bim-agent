"""Measure stroked PDF paths in paper millimetres, independently of a CAD host."""

from math import hypot
from typing import NamedTuple

from .engine import ProjectError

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


def strokes(page, *, supported=None):
    """Commit paths only at a stroke operator. A clipping path alone prints no ink."""
    from pypdf import Transformation

    matrix = Transformation().scale(MM, MM)
    width = 1.0
    stack, paths = [], []
    current = start = None
    stream = page.get_contents()
    if stream is None:
        return
    for args, op in stream.operations:
        if supported is not None and op not in supported:
            raise ProjectError(f"Unsupported review PDF operator: {op!r}")
        if op == b"q":
            stack.append((matrix, width))
        elif op == b"Q":
            if not stack:
                raise ProjectError("Unmatched PDF graphics state")
            matrix, width = stack.pop()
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
