"""Locate equipment labels and aligned dimensions in paper millimetres."""

import math
import shapely as sh


def objects(page, *, services_only=False):
    def xy(p):
        return page.world(p[0] / 1000, p[1] / 1000)

    for e in page.doc["entities"]:
        if services_only and e["layer"].startswith("A-"):
            continue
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


def _tag_options(
    page, anchors, limits, blocked, *, offsets=None, captions=None, expand=False
):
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
        choices = list(poses((x, y), width, offset + extra / 2))
        if expand:
            from bsa.textalloc.candidates import generate_candidates

            # Use the close candidates first. Keep a unique nearest symbol.
            more = generate_candidates(width, 3, x, y, 3, 3, 22, 16, 144, 0, None)
            choices.extend(
                sorted(
                    {(float(u), float(v)) for u, v, _, _ in more} - set(choices),
                    key=lambda t: (math.hypot(t[0] + width / 2 - x, t[1] + 1.5 - y), t),
                )
            )
        for a, b in choices:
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
    return options


def tags(page, anchors, limits, blocked, *, offsets=None, captions=None):
    """Reserve space for bold capitals, require a unique nearest symbol and try alternate sides."""
    options = _tag_options(
        page, anchors, limits, blocked, offsets=offsets, captions=captions
    )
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
    return [value[2] for value in result.values()]


def _dimension_options(scale, start, end, *, oblique=False):
    a, b = sorted([start, end])
    vertical = abs(a[0] - b[0]) < 1e-6
    if not oblique and not vertical and abs(a[1] - b[1]) > 1e-6:
        raise ValueError("Use axis-aligned runs for fan dimensions")
    span = math.dist(a, b)
    if not span > 1e-6:
        raise ValueError("Dimension needs two distinct ends")
    dx, dy = [(end - start) / span for start, end in zip(a, b)]
    for distance in (12, -12, 8, -8, 16, -16, 21, -21, 26, -26, 32, -32):
        gap = distance if vertical else -distance
        delta = (-dy * gap, dx * gap)
        c, d = [(x + delta[0], y + delta[1]) for x, y in (a, b)]
        x, y = (c[0] + d[0]) / 2, (c[1] + d[1]) / 2
        width = max(8, 1.5 * len(f"{span * scale:.2f}")) if oblique else 8
        label = sh.Polygon(
            [
                (x + u * dx - v * dy, y + u * dy + v * dx)
                for u, v in ((-width, -1), (width, -1), (width, 6), (-width, 6))
            ]
        )
        path = sh.LineString([a, c, d, b])
        yield (*a, *b, gap), label, path, sh.LineString([c, d])


def dimensions(page, paths, limits, *, blocked=(), oblique=False, reserved=()):
    """Order extensions by drawing axis, independently of flow direction."""
    frame = sh.box(*limits)
    ink = [*objects(page), *blocked]
    printed = []
    for start, end in paths:
        for spec, label, path, line in _dimension_options(
            page.scale, start, end, oblique=oblique
        ):
            if oblique and (
                not frame.covers(path) or any(line.distance(p) < 0.65 for p in ink)
            ):
                continue
            # Oblique details already supply buffered envelopes. The branch
            # plan reserves text boxes and also needs the extension line gap.
            if any(
                path.distance(p) <= (0 if oblique else 0.65) or label.intersects(p)
                for p in reserved
            ):
                continue
            if not frame.covers(label) or any(
                p.intersects(label) for p in ink + printed
            ):
                continue
            if any(path.intersects(p) for p in printed):
                continue
            page.dim(*spec)
            printed.extend([label, path.buffer(0.65)])
            break
        else:
            raise ValueError("No clear aligned dimension location")
    return printed


def _choose(groups, *, budget=4096):
    """Choose one nonintersecting geometry per group, tightest remaining first."""
    shapes = []
    choices = {}
    for key, group in groups.items():
        choices[key] = list(range(len(shapes), len(shapes) + len(group)))
        shapes.extend(box for _, box in group)
    index = sh.STRtree(shapes)
    blocked = {}

    def search(remaining):
        nonlocal budget
        if not remaining:
            return {}
        key = min(remaining, key=lambda k: len(remaining[k]))
        for i in remaining[key]:
            if budget <= 0:
                raise ValueError("Branch annotation search limit reached")
            budget -= 1
            if i not in blocked:
                blocked[i] = set(index.query(shapes[i], predicate="intersects"))
            rest = {
                k: [j for j in ids if j not in blocked[i]]
                for k, ids in remaining.items()
                if k != key
            }
            if all(rest.values()):
                solution = search(rest)
                if solution is not None:
                    solution[key] = groups[key][choices[key].index(i)][0]
                    return solution
        return None

    return search(choices)


def _joint(page, anchors, paths, limits):
    """Allow a dimension and any nearby tags to move together before writing."""
    frame = sh.box(*limits)
    obstacles = sh.STRtree(list(objects(page)))
    # Wall-to-hood dimensions terminate at the wall centre plane. Their line
    # can run into the wall, while all text must clear the architecture.
    services = sh.STRtree(list(objects(page, services_only=True)))
    options = {}
    for i, (start, end) in enumerate(paths):
        group = []
        for spec, label, path, line in _dimension_options(page.scale, start, end):
            area = label.union(path.buffer(0.65))
            if (
                frame.covers(area)
                and not len(obstacles.query(label, predicate="intersects"))
                and not len(services.query(line.buffer(0.65), predicate="intersects"))
            ):
                group.append((spec, area))
        options[i] = group
    tags = _tag_options(page, anchors, limits, (), expand=True)
    for key, group in tags.items():
        options[key] = [((x, y), box) for x, y, box in group]
    solution = _choose(options)
    if solution is None:
        raise ValueError("No clear aligned dimension and label layout")
    for i in range(len(paths)):
        page.dim(*solution[i])
    for key in anchors:
        page.text(*solution[key], key, 3, True)


def branch_annotations(page, anchors, paths, limits):
    """Keep all marks and dimensions. Reverse the reservation order on a tight plan."""
    entities = page.doc["entities"]
    start = len(entities)
    try:
        ink = dimensions(page, paths, limits)
        tags(page, anchors, limits, ink)
        return
    except ValueError:
        del entities[start:]
    try:
        boxes = tags(page, anchors, limits, [])
        dimensions(page, paths, limits, reserved=boxes)
        return
    except ValueError:
        del entities[start:]
        # A crowded branch may need its labels before its dimension, while
        # a neighbouring branch needs the opposite order. Preserve both.
        for count in range(1, len(paths)):
            try:
                ink = dimensions(page, paths[:count], limits)
                boxes = tags(page, anchors, limits, ink)
                dimensions(page, paths[count:], limits, reserved=[*ink, *boxes])
                return
            except ValueError:
                del entities[start:]
    try:
        _joint(page, anchors, paths, limits)
    except ValueError as exc:
        del entities[start:]
        raise ValueError(f"{page.doc['sheet']['number']} / {exc}") from exc
