"""Read visible plan curves from an AutoCAD round trip with bounded tessellation."""

from collections import Counter
import math
import shapely as sh
from ezdxf.disassemble import recursive_decompose


def curves(entity):
    kind = entity.dxftype()
    if kind == "LINE":
        yield [entity.dxf.start, entity.dxf.end]
    elif kind in ("ARC", "CIRCLE", "ELLIPSE"):
        if kind == "ELLIPSE":
            start, end = entity.dxf.start_param, entity.dxf.end_param
            radius = entity.dxf.major_axis.magnitude
            period = math.tau
        else:
            start, end = (
                (entity.dxf.start_angle, entity.dxf.end_angle)
                if kind == "ARC"
                else (0, 360)
            )
            radius = entity.dxf.radius
            period = 360
        sweep = (end - start) % period or period
        # Limit chord sag to 1 model mm. Refuse unreasonable input before allocation.
        count = max(
            8, math.ceil(math.tau * sweep / period * math.sqrt(abs(radius) / 8))
        )
        if count > 4096:
            raise ValueError("Plan curve exceeds the annotation review limit")
        yield list(entity.vertices(start + sweep * i / count for i in range(count + 1)))
    elif kind == "LWPOLYLINE":
        if len(entity) > 20000:
            raise ValueError("Plan polyline exceeds the annotation review limit")
        for segment in entity.virtual_entities():
            yield from curves(segment)


def annotation_lines(model, notes):
    """Ignore only straight leader/wing and landing segments tied to measured anchors."""
    layers = {e.dxf.layer for e in model.query("TEXT MTEXT")}
    anchors = [tuple(n["leader_mm"]) for n in notes if "leader_mm" in n]
    if not anchors:
        return set()
    segments = [e for e in model.query("LINE") if e.dxf.layer in layers]
    skip = set()
    for _ in range(2):
        points = sh.STRtree([sh.Point(xy) for xy in anchors])
        anchors = []
        for e in segments:
            if e.dxf.handle in skip:
                continue
            a, b = e.dxf.start.xy, e.dxf.end.xy
            for end, other in ((a, b), (b, a)):
                if len(points.query(sh.Point(end), predicate="dwithin", distance=0.1)):
                    skip.add(e.dxf.handle)
                    anchors.append(other)
                    break
        if not anchors:
            break
    return skip


def read(model, notes=()):
    skip = annotation_lines(model, notes)
    lines = []
    kinds = Counter()
    vertices = 0
    for n, e in enumerate(recursive_decompose(model), 1):
        if n > 100000:
            raise ValueError("Plan exceeds the annotation review limit")
        if e.dxf.handle in skip or e.dxf.get("invisible", 0):
            continue
        for pts in curves(e):
            vertices += len(pts)
            if vertices > 1000000:
                raise ValueError("Too many vertices for plan label review")
            line = sh.LineString([p.xy for p in pts])
            if not line.is_valid and line.length:
                raise ValueError("Invalid projected linework")
            if line.length:
                lines.append(line)
                kinds[e.dxftype()] += 1
    if not lines:
        raise ValueError("No plan curves found for annotation review")
    return sh.STRtree(lines), dict(kinds)
