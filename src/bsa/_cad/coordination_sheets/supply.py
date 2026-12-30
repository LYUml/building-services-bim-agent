"""Dedicated outside air routes with labelled cuts and measured terminal set-out."""

import shapely as sh

from . import projection
from .common import begin, close, label, sheet_number


def _space(bank):
    """Keep the vertical order of the projected points with room for two text lines."""
    n = len(bank)
    if n > 16:
        raise ValueError("Too many air callouts on a single plan")
    step = min(19, 202 / max(1, n - 1))
    positions = []
    for i, (x, y, uid) in enumerate(sorted(bank, key=lambda v: (v[1], v[0], v[2]))):
        low = positions[-1][1] + step if positions else 53
        high = 255 - step * (n - 1 - i)
        positions.append(((x, y), min(high, max(low, y)), uid))
    return positions


def _callouts(book, sheet, shapes):
    level = book.level
    banks = [[], []]
    columns = (73, 271)
    tree = sh.STRtree(list(shapes.values()))
    for uid, shape in shapes.items():
        if level.elements[uid].role == "fitting":
            continue
        x, y = shape.centroid.coords[0]

        def cost(side):
            ray = sh.LineString([(x, y), (columns[side], y)])
            return (len(tree.query(ray, predicate="crosses")) * 40 + ray.length + len(banks[side]) * 4, side)

        side = min(range(2), key=cost)
        if len(banks[side]) >= 16:
            side = 1 - side
        banks[side].append((x, y, uid))
    links = []
    cuts = {c["duct"]: i for i, c in enumerate(level.crossings)}
    leaders = []
    for side, bank in enumerate(banks):
        elbow = columns[side]
        text = 15 if not side else 273
        for anchor, y, uid in _space(bank):
            end = (elbow, y)
            shape = shapes[uid]
            e = level.elements[uid]
            elbow2 = 80 if not side else 264

            def leader(x):
                line = sh.LineString([anchor, (x, y)])
                a = line.interpolate(line.intersection(shape).length)
                return sh.LineString([a.coords[0], (x, y), end])

            routes = [
                leader(elbow2 + (-1 if side else 1) * i)
                for i in (0, 4, 8, 12, 16, 20)
                if abs(elbow2 - anchor[0]) > i + 5
            ]
            if not routes:
                routes = [leader(elbow2)]

            def score(line):
                return (
                    sum(line.crosses(l) for l in leaders),
                    len(tree.query(line, predicate="crosses")),
                    line.length,
                )

            route = min(routes, key=score)
            leaders.append(route)
            sheet.path(list(route.coords), "M-LEADER", uid)
            sheet.circle(route.coords[0], 0.52, "M-LEADER", uid)
            if e.role == "duct":
                lead = uid
                sub = f"ID {e.ports[0].size_m[0] * 1000:g}     /     {e.flow_l_s:g} L/s"
                if uid in cuts:
                    i = cuts[uid]
                    lead += f"     P{i + 1:02d}"
                    links.append((str(301 + i), (text - 1, y - 6, text + 56, y + 6)))
            elif e.role == "terminal":
                lead = uid + "    " + level.deliveries[uid]["zone"]
                sub = f"OUTLET    /    {e.flow_l_s:g} L/s"
            else:
                lead = uid + "    OA FEED"
                sub = f"INLET    /    {e.flow_l_s:g} L/s"
            label(sheet, text, y + 2, lead, 55, 2.6, bold=True, source=uid)
            label(sheet, text, y - 4.6, sub, 55, 2.23, source=uid)
            sheet.line(
                (text if not side else elbow, y), (elbow if not side else text + 56, y), "M-LEADER", uid
            )
    return links


def draw(book, view):
    level = book.level
    extents = level.geometry.allocations
    footprints = {k: extents[k].footprint for k in sorted(level.supply_ids)}
    f = projection.frame(footprints.values(), (172, 154), 162, 213)
    sheet = begin(
        book, view, "OUTDOOR AIR  /  DISTRIBUTION PLAN", frame=f, subtitle="FLOW IN L/s     /     BORE IN mm"
    )
    window = sh.box(82, 43, 262, 265)
    list(projection.fabric(sheet, level, window))
    list(projection.equipment(sheet, level, window, detail=True))
    for c in level.crossings:
        projection.opening(sheet, level, c, window)
    shapes = {key: projection.paper(f, shape) for key, shape in footprints.items()}
    links = _callouts(book, sheet, shapes)
    links.append(("201", (337, 209, 412, 249)))
    height = next(iter(level.runs)).axis_m[0][2]
    return close(
        book,
        view,
        sheet,
        "02",
        "Outdoor air distribution",
        "Use the register for segment end marks.",
        [
            (
                "DUCT NOTATION",
                [
                    "ID   Air passage diameter.",
                    f"Solid outline   {level.outer_m * 1000:g} mm reserve.",
                    "Dashed inner line   air bore.",
                    "Arrow   flow to terminal.",
                    f"Axis elevation   {height:+.3f} m.",
                ],
            ),
            (
                "SETTING OUT",
                [
                    "Circle in box   feed connection.",
                    "Cross in box   terminal.",
                    "Fitting boxes reserve the joint.",
                    "Check final bend radii on site.",
                    "Lengths    " + sheet_number(book, "201"),
                ],
            ),
            (
                "PASSAGES",
                [
                    "P marks refer to wall sections.",
                    "Select the duct label for the cut.",
                    f"Required gap   {level.clearance_m * 1000:g} mm.",
                    "Openings are provisional.",
                    "Verify structure and fire rating.",
                ],
            ),
        ],
        links,
    )
