"""Dedicated outside air routes with labelled cuts and measured terminal set-out."""

import shapely as sh

from . import leaders, projection
from .common import begin, close, label, sheet_number


def _callouts(book, sheet, targets, obstacles):
    level = book.level
    links = []
    for uid, route in leaders.place(targets, obstacles).items():
        elbow, y = route.coords[-1]
        left = elbow == leaders.LEFT
        text = 15 if left else 273
        e = level.elements[uid]
        sheet.path(list(route.coords), "M-LEADER", uid)
        sheet.circle(route.coords[0], leaders.RADIUS, "M-LEADER", uid)
        if e.role == "duct":
            lead = uid
            sub = f"ID {e.ports[0].size_m[0] * 1000:g}     /     {e.flow_l_s:g} L/s"
            mark, target = book.passages(uid)
            if target:
                lead += "     " + mark
                links.append((target, (text - 1, y - 6, text + 56, y + 6)))
        elif e.role == "terminal":
            lead = uid + "    " + level.deliveries[uid]["zone"]
            sub = f"OUTLET    /    {e.flow_l_s:g} L/s"
        else:
            lead = uid + "    OA FEED"
            sub = f"INLET    /    {e.flow_l_s:g} L/s"
        label(sheet, text, y + 2, lead, 55, 2.6, bold=True, source=uid)
        label(sheet, text, y - 4.6, sub, 55, 2.23, source=uid)
        sheet.line((text if left else elbow, y), (elbow if left else text + 56, y), "M-LEADER", uid)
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
    obstacles = []
    targets = {}
    for key, shape in projection.equipment(sheet, level, window, detail=True):
        if key in footprints and level.elements[key].role != "fitting":
            targets[key] = shape
        else:
            obstacles.append(shape.intersection(window))
    links = []
    for i, crossing in enumerate(level.crossings):
        box = projection.opening(sheet, level, crossing, window)
        obstacles.append(box)
        links.append((str(301 + i), box.bounds))
    links.extend(_callouts(book, sheet, targets, obstacles))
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
                    "Select a dashed box for its section.",
                    f"Required gap   {level.clearance_m * 1000:g} mm.",
                    "Openings are provisional.",
                    "Verify structure and fire rating.",
                ],
            ),
        ],
        links,
    )
