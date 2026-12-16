"""Audit full-size plan projections of horizontal, straight room-air branches."""

import math

import shapely as sh

TOL_MM = 0.2  # Same setting-out tolerance as the installation dimensions.


def _loops(space, layer, count, sheet):
    label = f"{sheet} {layer} air outlines"
    table = space.doc.layers
    if layer not in table:
        raise ValueError(label + " missing layer")
    state = table.get(layer)
    if state.is_off() or state.is_frozen() or not state.dxf.plot:
        raise ValueError(label + " hidden layer")
    loops = []
    for e in space.query("LWPOLYLINE"):
        if e.dxf.layer.upper() != layer:
            continue
        pts = list(e.vertices_in_wcs())
        if (
            not e.closed
            or e.dxf.invisible
            or e.has_arc
            or e.has_width
            or len(pts) != 4
            or any(not all(map(math.isfinite, p)) or abs(p.z) > TOL_MM for p in pts)
            or not sh.Polygon([p.vec2 for p in pts]).is_valid
        ):
            raise ValueError(label + " invalid outline " + e.dxf.handle)
        loops.append([p.vec2 for p in pts])
    if len(loops) != 2 * count:
        raise ValueError(f"{label} expected {2 * count}, found {len(loops)}")
    return loops


def _take(loops, target, label):
    matches = [
        i
        for i, pts in enumerate(loops)
        if math.dist([sum(axis) / 4 for axis in zip(*pts)], target) < TOL_MM
    ]
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous air outline " + label)
    return loops.pop(matches[0])


def _branch(loops, branch, label):
    ports = branch["ports"]
    width = branch["mm"]
    length = branch["m"] * 1000
    if (
        len(ports) != 2
        or not (0 < width < math.inf and 0 < length < math.inf)
        or not all(abs(p["mm"] - width) < TOL_MM for p in ports)
        or any(
            len(p["xyz"]) != 3 or not all(map(math.isfinite, p["xyz"])) for p in ports
        )
    ):
        raise ValueError("Invalid reopened duct " + label)
    (x, y, z), (a, b, h) = [[1000 * v for v in p["xyz"]] for p in ports]
    span = math.hypot(a - x, b - y)
    if not span or abs(h - z) >= TOL_MM or abs(span - length) >= TOL_MM:
        raise ValueError("Invalid horizontal duct span " + label)
    pts = _take(loops, [(x + a) / 2, (y + b) / 2], label)
    u, v = (a - x) / span, (b - y) / span
    # Resolve each actual corner along and across the measured connector axis.
    # Check edge lengths too. Two small corner errors can combine across a span.
    corners = {}
    for px, py in pts:
        station = (px - x) * u + (py - y) * v
        offset = (py - y) * u - (px - x) * v
        end = int(station > span / 2)
        side = 1 if offset > 0 else -1
        if math.hypot(station - end * span, offset - side * width / 2) >= TOL_MM:
            raise ValueError("Duct projection differs from RVT " + label)
        corners[end, side] = (px, py)
    if (
        len(corners) != 4
        or any(
            abs(math.dist(corners[i, -1], corners[i, 1]) - width) >= TOL_MM
            for i in (0, 1)
        )
        or any(
            abs(math.dist(corners[0, s], corners[1, s]) - length) >= TOL_MM
            for s in (-1, 1)
        )
    ):
        raise ValueError("Duct size differs from RVT " + label)


def verify(space, keys, items, sheet):
    """Match one terminal and one branch per circuit and air service."""
    for prefix, layer in (("S", "H-SUPPLY"), ("R", "H-RETURN")):
        loops = _loops(space, layer, len(keys), sheet)
        for key in keys:
            tag = prefix + key[1:]
            center = [1000 * t for t in items[tag]["xyz"][:2]]
            _take(loops, center, f"{sheet} {tag}")
            _branch(loops, items["B" + tag], f"{sheet} B{tag}")
