"""Locate equipment labels and aligned dimensions in paper millimetres."""

import math
import shapely as sh


def objects(page):
    def xy(p):
        return page.world(p[0] / 1000, p[1] / 1000)

    for e in page.doc["entities"]:
        if e["kind"] == "polyline":
            pts = list(map(xy, e["points"]))
            yield sh.Polygon(pts) if e["closed"] else sh.LineString(pts)
        if e["kind"] == "line":
            yield sh.LineString([xy(e["start"]), xy(e["end"])])


def poses(anchor, width, offset):
    x, y = anchor
    for a in (offset, offset + 2):
        yield (x - width / 2, y + a)
        yield (x + a, y - 1.5)
        yield (x - width - a, y - 1.5)
        yield (x - width / 2, y - a - 3)
        for dx in (a, -a - width):
            for dy in (a, -a - 3):
                yield (x + dx, y + dy)


def tags(page, anchors, limits, blocked, *, offsets=None, captions=None):
    """Reserve space for bold capitals, require a unique nearest symbol and try alternate sides."""
    frame = sh.box(*limits)
    obstacles = sh.STRtree([*objects(page), *blocked])
    options = {}
    for k, (x, y) in anchors.items():
        lines = captions[k] if captions else [k]
        if captions:
            from ezdxf.fonts import fonts

            width = 1.12 * max(
                fonts.make_font(
                    "arialbd.ttf" if i == 0 else "arial.ttf", cap_height=3
                ).text_width(line)
                for i, line in enumerate(lines)
            )
        else:
            width = 2.9 * len(k)
        extra = 5.2 * (len(lines) - 1)
        candidates = []
        offset = offsets[k] if offsets else 5.2
        for a, b in poses((x, y), width, offset + extra / 2):
            box = sh.box(
                a - 0.75, b - 1.5 - extra / 2, a + width + 0.75, b + 4.3 + extra / 2
            )
            if not frame.covers(box) or len(
                obstacles.query(box, predicate="intersects")
            ):
                continue
            centre = (a + width / 2, b + 1.5)
            if any(
                math.dist(centre, v) < math.dist(centre, (x, y)) + 2
                for key, v in anchors.items()
                if k != key
            ):
                continue
            candidates.append((a, b, box))
        if not candidates:
            raise ValueError("No clear label beside " + k)
        options[k] = candidates
    order = sorted(anchors, key=lambda k: len(options[k]))
    trials = 0

    def place(i, done):
        nonlocal trials
        if i == len(order):
            return done
        key = order[i]
        for a, b, p in options[key]:
            if trials >= 4096:
                break
            trials += 1
            if any(p.intersects(v[2]) for v in done.values()):
                continue
            result = place(i + 1, {**done, key: (a, b, p)})
            if result is not None:
                return result
        return None

    result = place(0, {})
    if result is None:
        raise ValueError("Separate the equipment labels across viewports")
    for key in anchors:
        x, y, _ = result[key]
        lines = captions[key] if captions else [key]
        for i, line in enumerate(lines):
            page.text(x, y + 5.2 * ((len(lines) - 1) / 2 - i), line, 3, i == 0)


def dimensions(page, paths, limits, *, blocked=()):
    """Order extensions by drawing axis, independently of flow direction."""
    frame = sh.box(*limits)
    ink = [*objects(page), *blocked]
    printed = []
    for start, end in paths:
        a, b = sorted([start, end])
        vertical = abs(a[0] - b[0]) < 1e-6
        if not vertical and abs(a[1] - b[1]) > 1e-6:
            raise ValueError("Use axis-aligned runs for fan dimensions")
        for distance in (12, -12, 8, -8, 16, -16, 21, -21, 26, -26, 32, -32):
            delta = (-distance, 0) if vertical else (0, -distance)
            c, d = [(x + delta[0], y + delta[1]) for x, y in (a, b)]
            centre = sh.Point((c[0] + d[0]) / 2, (c[1] + d[1]) / 2)
            x, y = centre.coords[0]
            label = (
                sh.box(x - 6, y - 8, x + 1, y + 8)
                if vertical
                else sh.box(x - 8, y - 1, x + 8, y + 6)
            )
            path = sh.LineString([a, c, d, b])
            if not frame.covers(label) or any(
                p.intersects(label) for p in ink + printed
            ):
                continue
            if any(path.intersects(p) for p in printed):
                continue
            page.dim(*a, *b, distance if vertical else -distance)
            printed.extend([label, path.buffer(0.65)])
            break
        else:
            raise ValueError("No clear aligned dimension location")
    return printed
