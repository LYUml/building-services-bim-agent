"""Scaled model-space key outside the room and an orthographic +Y-up camera."""

from math import dist, hypot

from ..readback import result_grid
from ..readback.footprints import polygon
from ..readback.glazing import locate

DATA = "13 BSA Workplane"
KEY = "14 BSA Value scale"
PANES = "15 BSA Projected glass"
INK = [23, 61, 80]
GLASS = [34, 125, 168]


def cell_name(row, field):
    return f"{row['sensor']}   /   {row['value']:.3f} {field['units']}"


def group_name(field):
    return "   /   ".join(
        (
            field["case"].upper(),
            field["title"],
            field["units"],
            "HOLD" if field["status"] == "hold" else "REVIEW",
        )
    )


def _windows(model, size, z):
    spans = {}
    for name, w in locate(model)[model.spaces[0].uid].items():
        a, b = w["polygon_m"][:2]
        dx, dy = b[0] - a[0], b[1] - a[1]
        distance = hypot(dx, dy)
        vx, vy = dy / distance, -dx / distance
        points = [
            [p[0] + vx * d * size, p[1] + vy * d * size, z]
            for p, d in ((a, 0.017), (b, 0.017), (b, 0.006), (a, 0.006))
        ]
        spans[name] = dict(loops_m=[points], rgb=GLASS)
    return spans


def plan(model, field):
    floor, _ = polygon(model.spaces[0])
    left, bottom, right, top = floor.bounds
    size = max(right - left, top - bottom)
    z = field["z_m"]
    cx = (left + right) / 2
    cy = (bottom + top) / 2 - size * 0.047
    base = cx - size * 0.5
    line = bottom - 0.108 * size
    patches = {}
    for i, step in enumerate(field["legend"]):
        x0 = base + size * i / 11
        x1 = x0 + size / 11
        y1 = line + size * 0.045
        points = [[x0, line, z], [x1, line, z], [x1, y1, z], [x0, y1, z]]
        patches[f"Scale {i:02d}"] = dict(loops_m=[points], rgb=step["rgb"])
    x = right + size * 0.045
    tip = top + size * 0.005
    patches["North"] = dict(
        loops_m=[
            [[x - 0.013 * size, tip - 0.06 * size, z], [x + 0.013 * size, tip - 0.06 * size, z], [x, tip, z]]
        ],
        rgb=INK,
    )
    maximum = field["display_maximum"]
    unit = field["units"]
    labels = [
        (group_name(field), [base, top + size * 0.068, z]),
        ("N", [x - 0.005 * size, tip + size * 0.018, z]),
        (f"0 {unit}", [base, line - size * 0.03, z]),
        (f"{maximum / 2:g} {unit}", [cx - 0.015 * size, line - size * 0.03, z]),
        (
            f"{maximum:g} {unit}" + (" +" if field["clipped_cells"] else ""),
            [base + 0.954 * size, line - size * 0.03, z],
        ),
    ]
    return dict(
        key=patches,
        panes=_windows(model, size, z),
        labels=labels,
        camera=dict(
            position=[cx, cy, z + 2 * max(size, model.spaces[0].height_m)],
            target=[cx, cy, z],
            up=[0, 1, 0],
            height_m=size * 1.39,
        ),
    )


def check(expected, actual, *, eps=result_grid.TOLERANCE):
    camera = actual["camera"]
    if (
        any(dist(camera[k], expected["camera"][k]) > eps for k in ("position", "target", "up"))
        or abs(camera["height_m"] - expected["camera"]["height_m"]) > eps
    ):
        raise ValueError("Unexpected workplane camera")
    labels = dict(actual["labels"])
    if len(labels) != len(actual["labels"]) or len(labels) != len(expected["labels"]):
        raise ValueError("Unexpected result label count")
    for text, position in expected["labels"]:
        if text not in labels or dist(position, labels[text]) > eps:
            raise ValueError("Missing, moved or changed result label")
    for name in ("panes", "key"):
        if expected[name].keys() != actual[name].keys():
            raise ValueError("Missing or extra map markers")
        for key, ref in expected[name].items():
            saved = actual[name][key]
            if (
                ref["rgb"] != saved["rgb"]
                or len(saved["loops_m"]) != 1
                or result_grid.match_loop(ref["loops_m"][0], saved["loops_m"][0], tolerance=eps) is None
            ):
                raise ValueError("Incorrect key, orientation or projected pane: " + key)
