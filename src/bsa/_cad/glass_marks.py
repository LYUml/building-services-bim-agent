"""Plan symbols for actual clear glass. Tick length is a paper convention."""

from math import dist

from shapely.geometry import LineString

INK = (151, 60, "#145A7C")


def spans(sheet, polygons, *, obstacles=None):
    """Show the measured extent even when its sill lies above a cut plane."""
    seen = set()
    for uid, polygon in polygons:
        a, b = map(sheet.frame.paper, polygon[:2])
        if (a, b) in seen:
            continue
        seen.add((a, b))
        mark(sheet, a, b, uid, obstacles)


def mark(sheet, a, b, uid, obstacles=None):
    width = dist(a, b)
    nx, ny = (b[1] - a[1]) / width, (a[0] - b[0]) / width
    strokes = [(a, b)]
    for x, y in (a, b):
        strokes.append(((x - 1.5 * nx, y - 1.5 * ny), (x + 1.5 * nx, y + 1.5 * ny)))
    for p, q in strokes:
        sheet.line(p, q, "A-NET-GLASS", uid)
        if obstacles is not None:
            obstacles.append(LineString([p, q]))
