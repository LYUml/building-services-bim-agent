"""Place paper labels using actual printed widths and model-space obstacles."""

from math import cos, sin, tau

from shapely import STRtree
from shapely.geometry import LineString, box
from shapely.ops import nearest_points

from ..sheet_templates.a3 import LABEL_REGION
from ..sheet_templates.canvas import text_width


class Labels:
    def __init__(self, sheet, obstacles, *, region=LABEL_REGION):
        self.sheet = sheet
        self.tree = STRtree(obstacles)
        self.used = []
        self.gaps = []
        self.placed = []
        self.viewport = box(*region)

    def place(
        self,
        uid,
        point,
        text,
        *,
        layer="BSA-INK",
        h=2.25,
        room=None,
        priority=False,
        offset=0.0,
        normal=None,
        outline=None,
    ):
        from shapely.geometry import Point

        lines = text.split("\n")
        width = max(text_width(value, h, priority) for value in lines)
        x, y = point
        # Width and descender padding also reserve space for the corresponding CAD label.
        w = (width * 1.07 + 2) / 2
        line_height = h * 1.7
        hh = (h * 1.4 + 1.8 + line_height * (len(lines) - 1)) / 2
        anchor = Point(point)
        offsets = [(0, 0)] if room is not None else []
        if room is not None:
            # A long, narrow room may place its inscribed circle near a terminal.
            # Try interior anchors before shifting a full label width.
            for alternative in (room.centroid, room.representative_point()):
                offsets.append((alternative.x - x, alternative.y - y))
        steps = [4, 8, 12, 16, 20] if room is not None else [4, 7, 11, 15]
        if room is None and not priority:
            steps += [3, 2.25]
        if normal is not None:
            # Try an orthogonal leader first on short straight duct segments.
            nx, ny = normal
            for extra in (4.5, 7.5, 11.5):
                reach = w * abs(nx) + hh * abs(ny) + offset + extra
                offsets.extend(((nx * reach, ny * reach), (-nx * reach, -ny * reach)))
        if outline is not None:
            x0, y0, x1, y1 = outline.bounds
            offset = max(offset, min(x1 - x0, y1 - y0) / 2)
            steps.extend([22, 28])
        for step in steps:
            dx = w + step + offset
            dy = hh + step + offset
            offsets.extend([(dx, dy), (-dx, dy), (dx, -dy), (-dx, -dy), (dx, 0), (-dx, 0), (0, dy), (0, -dy)])
        if room is not None:
            left, bottom, right, top = room.bounds
            sx, sy = right - left - 2 * w, top - bottom - 2 * hh
            if sx > 0 and sy > 0:
                candidates = [
                    (left + w + sx * i / 10 - x, bottom + hh + sy * j / 10 - y)
                    for i in range(1, 10)
                    for j in range(1, 10)
                ]
                offsets.extend(sorted(candidates, key=lambda p: p[0] ** 2 + p[1] ** 2))
        # Rotated devices can leave only a narrow wedge for a short leader.
        # Try this after the standard positions to keep old layouts stable.
        standard = len(offsets)
        if outline is not None:
            for extra in (1.2, 3, 5, 9, 14):
                for i in range(24):
                    u, v = cos(tau * i / 24), sin(tau * i / 24)
                    radius = w * abs(u) + hh * abs(v) + offset + extra
                    offsets.append((u * radius, v * radius))
        if normal is not None:
            for extra in (3.0, 6.0, 10, 16, 25, 35, 47, 64):
                reach = w * abs(nx) + hh * abs(ny) + offset + extra
                offsets.extend(((nx * reach, ny * reach), (-nx * reach, -ny * reach)))
        for index, (ox, oy) in enumerate(offsets):
            cx, cy = x + ox, y + oy
            area = box(cx - w, cy - hh, cx + w, cy + hh)
            if (
                not self.viewport.contains(area)
                or (room is not None and not room.contains(area))
                or len(self.tree.query(area, predicate="intersects"))
                or any(a.intersects(area) for a in self.used)
            ):
                continue
            if room is None:
                if index < standard:
                    goal = nearest_points(area, anchor)[0]
                else:
                    # End on the near edge along this ray. Snapping to the
                    # closest corner can turn the leader back through the duct.
                    inset = min(w / max(abs(ox), 1e-9), hh / max(abs(oy), 1e-9))
                    goal = Point(cx - ox * inset, cy - oy * inset)
                segment = LineString([anchor, goal])
                if any(segment.intersects(a) for a in self.used):
                    continue
                # Crossings at the symbol or actual line anchor are intentional.
                end = segment.length
                start = 3.15 if priority else offset + 0.22
                if outline is not None:
                    start = max(start, segment.intersection(outline).length + 0.1)
                if end <= start:
                    continue
                leader = LineString([segment.interpolate(start), goal])
                if len(self.tree.query(leader, predicate="crosses")):
                    continue
                self.sheet.line(tuple(leader.coords[0]), tuple(leader.coords[-1]), "M-LEADER", uid)
                if normal is not None:
                    self.sheet.circle(tuple(leader.coords[0]), 0.44, "M-LEADER", uid)
                self.used.append(leader.buffer(0.22))
            self.used.append(area)
            entities = []
            for i, value in enumerate(lines):
                baseline = cy - h * 0.40 + line_height * ((len(lines) - 1) * 0.5 - i)
                entities.append(
                    self.sheet.text(cx, baseline, value, h, layer, uid, bold=priority, align="center")
                )
            self.placed.append(dict(uid=uid, text=text, bounds_mm=area.bounds, entities=entities))
            return True
        self.gaps.append(dict(uid=uid, label=text, reason="no_clear_label_position"))
        return False
