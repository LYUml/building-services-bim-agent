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
    page,
    anchors,
    limits,
    blocked,
    *,
    offsets=None,
    captions=None,
    expand=False,
    permit_empty=False,
    line_targets=None,
):
    frame = sh.box(*limits)
    ink = list(objects(page))
    obstacles = sh.STRtree([*ink, *blocked])
    options = {}
    for k, (x, y) in anchors.items():
        target = None
        if k in (line_targets or {}):
            target = sh.LineString(line_targets[k])
            other_runs = [
                p
                for p in ink
                if p.geom_type == "LineString" and not p.equals_exact(target, 1e-6)
            ]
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
            if target is not None:
                # Parallel runs may have very different lengths. Midpoint
                # proximity alone can put an unled tag beside the wrong pipe.
                point = sh.Point(centre)
                if any(
                    line.distance(point) < target.distance(point) + 1
                    for line in other_runs
                ):
                    continue
            if any(
                math.dist(centre, v) < math.dist(centre, (x, y)) + 2
                for key, v in anchors.items()
                if k != key
            ):
                continue
            candidates.append((a, b, box))
        if not candidates and not permit_empty:
            raise ValueError("No clear label beside " + k)
        options[k] = candidates
    return options


def tags(
    page, anchors, limits, blocked, *, offsets=None, captions=None, line_targets=None
):
    """Reserve space for bold capitals, require a unique nearest symbol and try alternate sides."""
    options = _tag_options(
        page,
        anchors,
        limits,
        blocked,
        offsets=offsets,
        captions=captions,
        line_targets=line_targets,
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


def bent_leaders(xy, symbol, collision, obstacles, frame, width, extra):
    """Turn once in a clear area when a straight label would hide another target."""
    w, h = width + 1.5, 5.8 + extra
    diagonal = math.hypot(
        *[b - a for a, b in zip(symbol.bounds[:2], symbol.bounds[2:])]
    )
    angles = [math.radians(i) for i in range(0, 360, 3)]
    for angle in angles:
        dx, dy = math.cos(angle), math.sin(angle)
        aim = (xy[0] + dx * (diagonal + 20), xy[1] + dy * (diagonal + 20))
        arm = sh.LineString([xy, aim]).difference(symbol)
        if arm.geom_type != "LineString" or arm.is_empty:
            continue
        tip = arm.coords[0]
        wings = [
            (
                tip,
                (
                    tip[0] + dx * 2.8 + sign * dy * 0.85,
                    tip[1] + dy * 2.8 - sign * dx * 0.85,
                ),
            )
            for sign in (-1, 1)
        ]
        if len(
            collision.query(
                sh.MultiLineString(wings), predicate="dwithin", distance=0.65
            )
        ):
            continue
        for distance in (6, 11, 17, 24, 32, 43, 55, 70, 85, 100):
            bend = (tip[0] + distance * dx, tip[1] + distance * dy)
            leg = sh.LineString([tip, bend])
            if not frame.covers(leg) or len(
                collision.query(leg, predicate="dwithin", distance=0.65)
            ):
                break
            for turn in (30, -30, 60, -60, 90, -90):
                second = angle + math.radians(turn)
                u, v = math.cos(second), math.sin(second)
                for reach in (8, 18, 30, 45, 60, 80, 105, 135):
                    x = bend[0] + reach * u
                    y = bend[1] + reach * v
                    path = sh.LineString([bend, (x, y)])
                    if not frame.covers(path) or len(
                        collision.query(path, predicate="dwithin", distance=0.65)
                    ):
                        break
                    a = x - (w / 2 if abs(u) < 1e-8 else w if u < 0 else 0)
                    b = y - (h / 2 if abs(v) < 1e-8 else h if v < 0 else 0)
                    box = sh.box(a, b, a + w, b + h)
                    if not frame.covers(box) or len(
                        obstacles.query(box, predicate="intersects")
                    ):
                        continue
                    edges = [((x, y), bend), (bend, tip), *wings]
                    travel = sh.MultiLineString(edges).buffer(0.65)
                    if frame.covers(travel) and not len(
                        collision.query(travel, predicate="intersects")
                    ):
                        yield (
                            distance + reach + 14,
                            ((a + 0.75, b + 1.5 + extra / 2, edges), travel.union(box)),
                        )
                    break


def leaders(
    page,
    anchors,
    limits,
    walls,
    reserved,
    *,
    offsets,
    captions,
    line_targets=None,
    spread=False,
    refine=False,
    elbows=False,
):
    """Keep full duties and relocate congested tags with an explicit leader.

    Leaders can cross architectural outlines. They must avoid other
    equipment, runs, dimensions and labels. Work in paper millimetres.
    """
    from ezdxf.fonts import fonts
    from bsa.textalloc.candidates import generate_candidates

    close = _tag_options(
        page,
        anchors,
        limits,
        [*walls, *reserved],
        offsets=offsets,
        captions=captions,
        expand=True,
        permit_empty=True,
        line_targets=line_targets,
    )
    ink = list(objects(page))
    obstacles = sh.STRtree([*ink, *reserved, *walls])
    frame = sh.box(*limits)
    groups = {}
    for key, xy in anchors.items():
        group = groups[key] = [((x, y, None), box) for x, y, box in close[key]]
        point = sh.Point(xy)
        linear = key in (line_targets or {})
        if linear:
            target = sh.LineString(line_targets[key])
            own = [
                p
                for p in ink
                if p.geom_type == "LineString"
                and p.equals_exact(target, 1e-6)
                and p.distance(point) < 1e-6
            ]
            if len(own) != 1 or point.distance(target.boundary) < 1:
                raise ValueError("Check leader centreline target " + key)
        else:
            own = [p for p in ink if p.geom_type == "Polygon" and p.contains(point)]
        if len(own) != 1:
            if group:
                continue
            raise ValueError("Missing unique leader target " + key)
        symbol = own[0]
        tip = symbol.buffer(0.001)
        collision = sh.STRtree(
            [p for p in ink if p is not symbol and not p.covered_by(tip)]
            + list(reserved)
        )
        width = 1.12 * max(
            fonts.make_font(
                "arialbd.ttf" if i == 0 else "arial.ttf", cap_height=3
            ).text_width(line)
            for i, line in enumerate(captions[key])
        )
        extra = 5.2 * (len(captions[key]) - 1)
        choices = []

        def slots(xy):
            # On a narrow plan, the free strips at either side of a bank
            # can take several stacked duties. Offer several bearings per
            # strip before the normal radial search. All clearance, wing
            # and target checks below still apply.
            if spread:
                for sign in (-1, 1):
                    for dist in (12, 24, 40, 65, 90, 120):
                        a = xy[0] + dist if sign > 0 else xy[0] - dist - width - 1.5
                        for dy in (
                            0,
                            -6,
                            6,
                            12,
                            -12,
                            18,
                            -18,
                            24,
                            -24,
                            36,
                            -36,
                            48,
                            -48,
                        ):
                            b = xy[1] - 2.9 - extra / 2 + dy
                            yield a, b, a + width + 1.5, b + 5.8 + extra
            # A narrow free strip between two services can fall between
            # the first polar samples. Refine only targets with few options.
            for radius_x, radius_y, count in [(70, 54, 360), (105, 105, 1800)]:
                yield from generate_candidates(
                    width + 1.5,
                    5.8 + extra,
                    *xy,
                    offsets[key],
                    offsets[key],
                    radius_x,
                    radius_y,
                    count,
                    0,
                    None,
                )
                if len(group) + len(choices) >= (100 if refine else 6):
                    return

            # Aim at the nearest visible corner of the label.
            # A narrow path between service runs can reach the margin
            # before it opens up enough for the full caption.
            if refine and len(group) + len(choices) < 60:
                for degrees in range(360):
                    angle = math.radians(degrees)
                    dx, dy = math.cos(angle), math.sin(angle)
                    w, h = width + 1.5, 5.8 + extra
                    for d in (
                        15,
                        20,
                        25,
                        30,
                        35,
                        40,
                        50,
                        60,
                        70,
                        80,
                        90,
                        105,
                        120,
                        135,
                        150,
                        165,
                        180,
                    ):
                        x = (
                            xy[0]
                            + d * dx
                            - (w / 2 if abs(dx) < 1e-8 else w if dx < 0 else 0)
                        )
                        y = (
                            xy[1]
                            + d * dy
                            - (h / 2 if abs(dy) < 1e-8 else h if dy < 0 else 0)
                        )
                        yield x, y, x + w, y + h

        def stations():
            yield xy
            # A shorter parallel service can enclose the middle of this
            # pipe while leaving its distal end accessible. Slide the
            # arrow tip along this same line, clear of both connectors.
            if linear:
                for fraction in (
                    0.75,
                    0.25,
                    0.875,
                    0.125,
                    0.625,
                    0.375,
                    0.9375,
                    0.0625,
                ):
                    spot = target.interpolate(fraction, normalized=True)
                    if spot.distance(target.boundary) >= 3:
                        yield spot.coords[0]

        for station in stations():
            point = sh.Point(station)
            for x, y, u, v in slots(station):
                box = sh.box(x, y, u, v)
                if not frame.covers(box) or len(
                    obstacles.query(box, predicate="intersects")
                ):
                    continue
                end = sh.shortest_line(point, box).coords[-1]
                toward = sh.LineString([end, station])
                if toward.length < 5:
                    continue
                if linear:
                    # End on the indicated pipe. A grazing leader can look like
                    # an extension of the run or put a wing across its centreline.
                    if symbol.distance(toward.interpolate(-3)) < 1.5:
                        continue
                    line = toward
                else:
                    line = toward.difference(symbol)
                if line.geom_type != "LineString" or line.length < 5:
                    continue
                # Two short wings outside the outline at the target.
                a, b = line.coords[0], line.coords[-1]
                dx, dy = ((u - v) / line.length for u, v in zip(a, b))
                edges = [(a, b)] + [
                    (
                        b,
                        (
                            b[0] + dx * 2.8 + sign * dy * 0.85,
                            b[1] + dy * 2.8 - sign * dx * 0.85,
                        ),
                    )
                    for sign in (-1, 1)
                ]
                travel = sh.MultiLineString(edges).buffer(0.65)
                if not frame.covers(travel) or len(
                    collision.query(travel, predicate="intersects")
                ):
                    continue
                choices.append(
                    (
                        line.length,
                        (
                            (float(x + 0.75), float(y + 1.5 + extra / 2), edges),
                            travel.union(box),
                        ),
                    )
                )
            if choices or group:
                break
        if elbows and refine and not linear and len(choices) < 135 and not group:
            choices.extend(
                bent_leaders(xy, symbol, collision, obstacles, frame, width, extra)
            )
        count = 280 if refine else (120 if spread else 24)
        group.extend(q for _, q in sorted(choices, key=lambda e: e[0])[:count])
        if not group:
            raise ValueError("No clear leader or local duty label beside " + key)
    # A dense plan may already fit after choosing the most constrained
    # labels first. Avoid building all pairwise exclusions in that case.
    if refine and spread:
        try:
            selected = _choose(groups)
        except ValueError:
            selected = None
        if selected is None:
            selected = _choose(groups, prune=True)
    else:
        selected = _choose(groups, prune=spread)
    if selected is None:
        raise ValueError("No collision-free routed air caption layout")
    protected = []
    for key in anchors:
        x, y, edges = selected[key]
        protected.append(
            next(shape for option, shape in groups[key] if option == selected[key])
        )
        if edges:
            for a, b in edges:
                page.line(*a, *b, "H-NOTE")
        lines = captions[key]
        for i, line in enumerate(lines):
            page.text(x, y + 5.2 * ((len(lines) - 1) / 2 - i), line, 3, i == 0)
    return protected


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


def _choose(groups, *, budget=4096, prune=False):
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

    if not prune:
        return search(choices)

    # Remove poses without support from every other group. Revisit
    # remaining poses if another group lost its last compatible option.
    live = choices
    while True:
        kept = {}
        for k, ids in live.items():
            valid = []
            for i in ids:
                if i not in blocked:
                    blocked[i] = set(index.query(shapes[i], predicate="intersects"))
                if all(
                    t == k or any(j not in blocked[i] for j in other)
                    for t, other in live.items()
                ):
                    valid.append(i)
            if not valid:
                return None
            kept[k] = valid
        if kept == live:
            return search(kept)
        live = kept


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
