"""Compare the actual AutoCAD layout with the reopened Revit plan crops."""

import math
from .storey_layout import on_plan_axes


def verify(layout, views, origin):
    paper = []
    for entity in layout.query("VIEWPORT"):
        # The paper layout has its own viewport with ID 1.
        if entity.dxf.id == 1:
            continue
        d = entity.dxf
        if (
            d.status == 0
            or d.width <= 0
            or d.height <= 0
            or d.view_height <= 0
            or not d.view_direction_vector.isclose((0, 0, 1))
        ):
            raise ValueError("Invalid AutoCAD air viewport")
        paper.append((d.view_height / d.height, entity))
    if len(paper) != len(views):
        raise ValueError("Reopened DWG viewport count differs from the RVT")
    result = []
    for (scale, entity), view in zip(sorted(paper, key=lambda row: row[0]), views):
        d = entity.dxf
        x, y = d.center.x - origin[0], d.center.y - origin[1]
        width, height = d.width, d.height
        a, b, c, e = view["viewport_mm"]
        if not math.isclose(scale, view["scale"], abs_tol=1e-6) or not all(
            abs(actual - expected / scale) < 0.15
            for actual, expected in zip((width, height), view["crop_size_mm"])
        ):
            raise ValueError("Changed DWG viewport scale or crop")
        if not (
            a - 0.15 <= x - width / 2
            and x + width / 2 <= c + 0.15
            and b - 0.15 <= y - height / 2
            and y + height / 2 <= e + 0.15
        ):
            raise ValueError("Changed DWG viewport location")
        result.append(dict(denominator=view["scale"], size_mm=[width, height]))
    if len(views) == 2:
        # Revit moves the key plan's model-space entities when merging views.
        # Compare the locator rectangle in paper space instead of assuming it
        # shares the detailed plan's model coordinates.
        key = views[1]
        primary = views[0]
        scale, entity = max(paper, key=lambda row: row[0])
        project = entity.get_transformation_matrix().transform
        dx, dy = on_plan_axes(key, primary["crop_center_mm"])
        x = entity.dxf.center.x + dx / scale
        y = entity.dxf.center.y + dy / scale
        w, h = (v / (2 * scale) for v in primary["crop_size_mm"])
        pts = [(x - w, y - h), (x + w, y - h), (x + w, y + h), (x - w, y + h)]
        edges = list(zip(pts, pts[1:] + pts[:1]))
        seen = [0] * 4
        for line in layout.doc.modelspace().query("LINE"):
            p, q = (
                tuple(project(point))[:2] for point in (line.dxf.start, line.dxf.end)
            )
            for i, (a, b) in enumerate(edges):
                if (
                    min(
                        max(math.dist(a, p), math.dist(b, q)),
                        max(math.dist(a, q), math.dist(b, p)),
                    )
                    < 0.15
                ):
                    seen[i] += 1
        if seen != [1] * 4:
            raise ValueError("Whole-floor locator does not match the primary plan")
        result[1]["locator_edges"] = 4
    return result
