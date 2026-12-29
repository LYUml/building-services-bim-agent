"""Horizontal architectural section for a ventilation plan. No inferred door swings."""

from collections import Counter
from math import dist

from shapely import LineString, Polygon, get_parts
from shapely.affinity import rotate
from shapely.geometry import box

CUT_ABOVE_FLOOR_M = 1.20
LAYERS = {
    "A-WALL": (8, 20, "#737373"),
    "A-COLS": (8, 25, "#595959"),
    "A-RAIL": (8, 13, "#919191"),
    "A-STEP": (8, 13, "#9e9e9e"),
    "A-SECT": (9, 13, "#b4b4b4"),
}
SOLID = {"wall": "A-WALL", "column": "A-COLS", "railing": "A-RAIL", "stair_zone": "A-STEP"}


def layers(model, base):
    if model.glazing:
        from ..glass_marks import INK

        base = {**base, "A-NET-GLASS": INK}
    return {**base, **LAYERS} if model.architecture else base


def level(model):
    if not model.spaces or any(not s.loops_m for s in model.spaces):
        raise ValueError("Select one measured floor for the architectural cut")
    return min(s.loops_m[0][0][2] for s in model.spaces) + CUT_ABOVE_FLOOR_M


def visible(model):
    if not model.architecture:
        return
    z = level(model)
    for part in sorted(model.architecture, key=lambda p: p.uid):
        bottom = part.loops_m[0][0][2]
        if part.kind in ("railing", "stair_zone") or bottom <= z < bottom + part.height_m:
            yield part


def _draw(sheet, line, crop, layer, uid):
    for g in get_parts(line.intersection(crop) if crop is not None else line):
        if g.geom_type != "LineString" or g.length < 1e-4:
            continue
        pts = list(g.coords)
        if len(pts) == 2:
            sheet.line(pts[0], pts[1], layer, uid)
        elif g.is_ring:
            sheet.path(pts[:-1], layer, uid, closed=True)
        else:
            sheet.path(pts, layer, uid)


def _hatch(sheet, shape, crop, uid, step):
    region = shape if crop is None else shape.intersection(crop)
    if region.is_empty or region.area < 1:
        return
    local = rotate(region, -45, origin=(0, 0))
    x0, y0, x1, y1 = local.bounds
    y = (y0 // step + 1) * step
    while y < y1:
        for line in get_parts(local.intersection(LineString([(x0 - 1, y), (x1 + 1, y)]))):
            if line.length >= 0.4:
                _draw(sheet, rotate(line, 45, origin=(0, 0)), None, "A-SECT", uid)
        y += step


def _opening(sheet, shape, crop, part):
    # Two strokes for window extents and one for a doorway. Neither line
    # spacing nor door handing is a surveyed frame detail.
    pts = list(shape.minimum_rotated_rectangle.exterior.coords)
    a, b = max(zip(pts, pts[1:]), key=lambda pair: dist(*pair))
    width = dist(a, b)
    dx, dy = (b[0] - a[0]) / width, (b[1] - a[1]) / width
    c = shape.minimum_rotated_rectangle.centroid
    window = part.kind == "window_opening"
    for off in (-0.32, 0.32) if window else (0.0,):
        line = LineString([(c.x + dx * t - dy * off, c.y + dy * t + dx * off) for t in (-width, width)])
        _draw(sheet, line.intersection(shape), crop, "A-GLAZ" if window else "A-DOOR", part.uid)


def draw(sheet, model, obstacles, *, region=None):
    crop = box(*region) if region else None
    selected = []
    for part in visible(model):
        loops = [[sheet.frame.paper(q) for q in ring] for ring in part.loops_m]
        shape = Polygon(loops[0], loops[1:])
        if not shape.is_valid or shape.area <= 0:
            raise ValueError("Invalid architectural cut profile: " + part.uid)
        if crop is not None and not crop.intersects(shape):
            continue
        selected.append(part)
        obstacles.append(shape)
        if part.kind in SOLID:
            for edge in [shape.exterior, *shape.interiors]:
                _draw(sheet, LineString(edge), crop, SOLID[part.kind], part.uid)
            if part.kind in ("wall", "column"):
                _hatch(sheet, shape, crop, part.uid, 2.2 if part.kind == "wall" else 1.2)
        else:
            _opening(sheet, shape, crop, part)
    return dict(
        cut_z_m=level(model),
        above_floor_m=CUT_ABOVE_FLOOR_M,
        counts=dict(sorted(Counter(p.kind for p in selected).items())),
        references={p.uid: p.source_uid for p in selected},
    )
