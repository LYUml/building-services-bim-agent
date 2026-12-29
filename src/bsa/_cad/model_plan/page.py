"""A3 coordination viewport and discipline layer settings."""

from ..readback.envelopes import corners
from ..sheet_templates import FRAME_LAYERS
from ..sheet_templates.a3 import PLAN_CENTRE, PLAN_SIZE
from ..sheet_templates.canvas import Frame

LAYERS = {
    **FRAME_LAYERS,
    "A-ROOM": (8, 18, "#757575"),
    "A-VOID": (8, 18, "#686868"),
    "A-TAG": (8, 18, "#575757"),
    "A-DOOR": (8, 20, "#676767"),
    "A-GLAZ": (8, 18, "#676767"),
    "M-SAD": (1, 35, "#111111"),
    "M-RAD": (6, 35, "#111111"),
    "M-EAD": (3, 35, "#111111"),
    "M-SEGMENT": (7, 30, "#161616"),
    "M-AXIS": (8, 13, "#494949"),
    "M-FLEX": (4, 25, "#191919"),
    "M-NODE": (7, 35, "#101010"),
    "M-DIM": (7, 18, "#111111"),
    "M-LEADER": (7, 18, "#111111"),
    "M-OPEN": (30, 30, "#222222"),
    "M-REVIEW": (1, 50, "#101010"),
}


def fit(model):
    positions = [v for room in model.spaces for loop in room.loops_m for v in loop]
    levels = {round(v[2], 3) for v in positions}
    if len(levels) > 1:
        raise ValueError("Select a single storey with horizontal room boundaries for the plan")
    positions.extend(v for part in model.architecture for loop in part.loops_m for v in loop)
    for e in model.elements:
        positions.extend(e.axis_m)
        positions.extend(corners(e))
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
    cx, cy = PLAN_CENTRE
    for scale in (10, 20, 25, 40, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500):
        if width <= scale * PLAN_SIZE[0] and height <= scale * PLAN_SIZE[1]:
            return Frame(scale, (x1 + x0) * 500 - cx * scale, (y1 + y0) * 500 - cy * scale, (x0, y0, x1, y1))
    raise ValueError("Select a smaller area for the A3 coordination plan")
