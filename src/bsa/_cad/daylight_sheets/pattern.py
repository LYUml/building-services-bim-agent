"""Monochrome-safe diagonal strokes clipped to each measured illuminance band."""

from math import ceil, floor, sqrt

from shapely import MultiLineString, from_wkt, get_parts, union_all
from shapely.affinity import affine_transform


def _segments(shape):
    if shape.is_empty:
        return
    if shape.geom_type == "LineString":
        yield shape
    elif shape.geom_type in ("MultiLineString", "GeometryCollection"):
        for part in get_parts(shape):
            yield from _segments(part)


def stroke(sheet, shape, band, source):
    """Use a common paper origin so adjacent swatches have continuous hatching."""
    if band.pitch <= 0 or shape.is_empty:
        return
    x, y, u, v = shape.bounds
    span = band.pitch * sqrt(2)
    m = band.slope
    origin = min(y - m * x, y - m * u)
    end = max(v - m * x, v - m * u)
    strokes = MultiLineString(
        [
            [(x - 1, m * (x - 1) + i * span), (u + 1, m * (u + 1) + i * span)]
            for i in range(floor(origin / span), ceil(end / span) + 1)
        ]
    )
    for piece in _segments(strokes.intersection(shape)):
        if piece.length > 0.03:
            sheet.line(
                piece.coords[0], piece.coords[-1], "E-LUX-" + band.key, source, classification="calculated"
            )


def cross(sheet, point, source):
    x, y = point
    for sign in (-1, 1):
        sheet.line(
            (x - 0.74, y - 0.74 * sign),
            (x + 0.74, y + 0.74 * sign),
            "E-ORDER",
            source,
            classification="calculated",
        )


def draw(sheet, samples, source):
    regions = {}
    frame = sheet.frame
    factor = 1000 / frame.scale
    transform = (factor, 0, 0, factor, -frame.left / frame.scale, -frame.bottom / frame.scale)
    for point, band in samples:
        if band.pitch:
            regions.setdefault(band, []).append(from_wkt(point.footprint))
    for band, patches in regions.items():
        polygon = affine_transform(union_all(patches), transform)
        stroke(sheet, polygon, band, source)
        for part in get_parts(polygon):
            for ring in (part.exterior, *part.interiors):
                sheet.path(list(ring.coords)[:-1], "E-STEP", source, closed=True, classification="calculated")
    for point, band in samples:
        if band.key == "X0":
            cross(sheet, frame.paper(point.xyz), source + "#" + point.key)
        sheet.circle(
            frame.paper(point.xyz),
            0.27,
            "E-POINT-" + band.key,
            source + "#" + point.key,
            classification="calculated",
        )
