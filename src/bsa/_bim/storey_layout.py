"""Size Revit air plans and verify their paper footprints, all in millimetres.

Shared by the private Revit command and independent controller. Points are
already in the plan crop's axes, including rotated project coordinates.
"""

import math


def storey_layout(rooms, members, annotations, width, height):
    if not (width > 0 and height > 0 and math.isfinite(width + height)):
        raise ValueError("A finite sheet size is required")
    if not rooms or not members:
        raise ValueError("Room and member extents are both required for a floor plan")

    def bounds(points, pad):
        xs, ys = zip(*points)
        if not all(math.isfinite(v) for v in xs + ys):
            raise ValueError("Invalid floor extents")
        return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)

    def fit(rect, w, h):
        ratio = max(
            (rect[2] - rect[0]) / (width * w), (rect[3] - rect[1]) / (height * h)
        )
        return next(
            (
                s
                for s in (25, 40, 50, 75, 100, 125, 150, 200, 250, 300, 500)
                if s >= ratio
            ),
            None,
        )

    focus = bounds(rooms + annotations, 900)
    entire = bounds(rooms + annotations + members, 1800)
    single = fit(entire, 0.78, 0.78)
    if single is None:
        raise ValueError("Floor exceeds the available paper and scales")
    detail = fit(focus, 0.645, 0.78)
    key = fit(entire, 0.226, 0.395)
    if detail and key and detail * 1.25 <= single:
        return [(focus, detail, 0.365, 0.52), (entire, key, 0.835, 0.73)]
    return [(entire, single, 0.45, 0.52)]


def on_plan_axes(view, point):
    delta = [a - b for a, b in zip(point, view["crop_center_mm"])]
    return tuple(
        sum(a * b for a, b in zip(delta, view[axis])) for axis in ("crop_x", "crop_y")
    )


def verify_floor_coverage(views, inventory, notes):
    for i, view in enumerate(views):
        axes = view["crop_x"], view["crop_y"]
        if (
            any(not math.isclose(math.hypot(*axis), 1, abs_tol=1e-7) for axis in axes)
            or not math.isclose(
                axes[0][0] * axes[1][1] - axes[1][0] * axes[0][1], 1, abs_tol=1e-7
            )
            or axes != (views[0]["crop_x"], views[0]["crop_y"])
        ):
            raise ValueError("The air view axes are inconsistent")
        points = [
            p for room in inventory["rooms"] for ring in room["loops_mm"] for p in ring
        ]
        points.extend(
            note[k] for note in notes for k in ("xy_mm", "leader_mm") if k in note
        )
        if i == len(views) - 1:
            for e in inventory["elements"]:
                if e.get("bounds_mm"):
                    a, b = e["bounds_mm"]
                    points.extend((x, y) for x in (a[0], b[0]) for y in (a[1], b[1]))
                else:
                    points.extend(e["path_mm"])
        for p in points:
            if not all(
                abs(v) <= span / 2 + 0.1
                for v, span in zip(on_plan_axes(view, p), view["crop_size_mm"])
            ):
                raise ValueError("Floor crop loses a room, annotation or service")


def verify_floor_views(sheet, primary_name, level):
    views = sheet["plans"]
    if len(views) not in (1, 2):
        raise ValueError("Expected one air plan and at most one context view")
    primary = views[0]
    if primary["name"] != primary_name or not primary["target_visible"]:
        raise ValueError("The labelled plan must display the specified terminal")
    if len(views) == 2:
        key = views[1]
        if (
            key["name"] != primary_name + " / Key plan"
            or key["notes"]
            or key["id"] == primary["id"]
            or key["scale"] <= primary["scale"]
            or not key["target_visible"]
        ):
            raise ValueError("Missing or ambiguous whole-floor key plan")
    width, height = sheet["paper_mm"]
    if not (math.isfinite(width + height) and width > 0 and height > 0):
        raise ValueError("Invalid reopened paper")
    occupied = []
    for i, view in enumerate(views):
        if view["level"] != level or not view["crop_active"] or view["scale"] <= 0:
            raise ValueError("Invalid air plan datum, crop or scale")
        for rect in view["viewport_mm"], view["label_mm"]:
            x, y, u, v = rect
            if not (0 <= x < u <= width and 0 <= y < v <= height):
                raise ValueError("Viewport or its title falls outside the paper")
            if u > width * 0.805 and y < height * 0.39:
                raise ValueError("Viewport intrudes into the title area")
            if any(
                j != i and min(c, u) > max(a, x) and min(d, v) > max(b, y)
                for j, (a, b, c, d) in occupied
            ):
                raise ValueError("Plan and key viewport or title overlap")
            occupied.append((i, rect))
