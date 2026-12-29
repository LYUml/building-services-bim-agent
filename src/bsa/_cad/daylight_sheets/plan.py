"""Scaled sensor plans with measured glass spans and signed differences."""

from math import dist

from shapely import box, from_wkt

from ..glass_marks import spans
from ..sheet_templates.views import dash, fit, strip
from . import bands, legend, pattern, schedule
from .common import head


def samples(book, view):
    if view.delta:
        return tuple(
            (p, bands.select(delta, flag))
            for (p, _, _, delta, _, _), flag in zip(book.differences, book.flags, strict=True)
        )
    return tuple((p, bands.select(v)) for p, v in zip(view.case.points, view.case.values, strict=True))


def _shell(sheet, room, source):
    frame = sheet.frame
    sheet.path([frame.paper(p) for p in list(room.exterior.coords)[:-1]], "A-WALL", source, closed=True)
    if room.equals(box(*room.bounds)):
        a, b, c = (
            frame.paper(room.bounds[:2]),
            frame.paper(room.bounds[2:]),
            frame.paper((room.bounds[2], room.bounds[1])),
        )
        sheet.dim(a, c, -9, source=source)
        sheet.dim(a, (a[0], b[1]), 9, source=source)


def _panes(sheet, geometry, prior):
    if prior is not None:
        for uid, pane in prior["openings"].items():
            if pane == geometry["openings"][uid]:
                continue
            a, b = map(sheet.frame.paper, pane["polygon_m"][:2])
            width = dist(a, b)
            dx, dy = (b[1] - a[1]) / width, (a[0] - b[0]) / width
            x, y = a[0] + 3 * dx, a[1] + 3 * dy
            u, v = b[0] + 3 * dx, b[1] + 3 * dy
            dash(sheet, (x, y), (u, v), "A-BASE-GLAZ", uid, pitch=2.25)
            for p, q in ((x, y), (u, v)):
                sheet.line((p - dx, q - dy), (p + dx, q + dy), "A-BASE-GLAZ", uid)
    spans(sheet, ((uid, w["polygon_m"]) for uid, w in geometry["openings"].items()))


def _extremes(book, sheet):
    changes = [row[3] for row in book.differences]
    indices = (changes.index(min(changes)), len(changes) - 1 - list(reversed(changes)).index(max(changes)))
    previous = None
    for code, i in zip(("A", "B"), indices, strict=True):
        point = book.differences[i][0]
        x, y = sheet.frame.paper(point.xyz)
        side = 265 if x >= 142 else 17
        y_tag = y
        if previous and previous[0] == side and abs(previous[1] - y) < 13:
            y_tag = previous[1] + 14 if previous[1] < 180 else previous[1] - 14
        previous = (side, y_tag)
        source = book.source + "#" + point.key
        sheet.circle((x, y), 1.9, "BSA-RULE", source, classification="calculated")
        separation = dist((x, y), previous)
        dx, dy = (side - x) / separation, (y_tag - y) / separation
        sheet.line(
            (x + dx * 1.9, y + dy * 1.9),
            (side - dx * 5, y_tag - dy * 5),
            "BSA-RULE",
            source,
            classification="calculated",
        )
        sheet.circle(previous, 5, "BSA-RULE", source, classification="calculated")
        sheet.text(side, y_tag - 1.45, code, 2.9, bold=True, align="center", source=source)
    return indices


def _glass(case):
    values = {
        m["visible_transmittance"] for m in case.optics["materials"].values() if "visible_transmittance" in m
    }
    if len(values) == 1:
        return f"Assumed visible transmittance   {next(iter(values)):.2f}"
    return "See optics.json for assumed glass."


def _notes(sheet, book, view):
    c = view.case
    data = c.report
    sky = book.sky
    strip(
        sheet,
        264,
        "OVERCAST    /    LOCAL TIME",
        [
            sky["local_time"].replace("T", "    "),
            f"Reference   {sky['diffuse_horizontal_lux']:,.0f} lx",
            f"Outside check   {data['exterior']['computed_lux']:,.1f} lx",
            f"Plane   {c.height * 1000:g} mm above floor",
        ],
        source=c.report_hash,
    )
    strip(
        sheet,
        228,
        "WORKPLANE    /    FINE GRID",
        [
            f"{len(c.points):,} points   /   {c.geometry['area_m2']:.3f} m2",
            f"Nominal pitch   {book.settings['coarse_spacing_m'] * 500:g} mm",
            "Clipped areas determine weights.",
            _glass(c),
        ],
        source=c.report_hash,
    )
    strip(
        sheet,
        193,
        "READ WITH THE CHECKS",
        [
            "See " + book.number(book.views[-1]) + " for sampling changes.",
            "Check all flagged values before use.",
        ],
        source=c.report_hash,
    )


def _caption(book, view):
    def sill(pane):
        a, b = pane["polygon_m"][:2]
        return tuple((x + y) / 2 for x, y in zip(a, b, strict=True))

    case = view.case
    if book.comparison:
        changed = book.comparison["changed_windows"]
        if len(changed) == 1:
            uid = changed[0]
            a, b = (c.geometry["openings"][uid] for c in book.cases)
            values = (1000 * (y - x) for x, y in zip(sill(a), sill(b), strict=True))
            shifts = "    ".join(f"{axis} {v:+z.2f}" for axis, v in zip("XYZ", values, strict=True))
            if view.delta:
                return f"{uid}    /    Shift of sill centre in mm    /    {shifts}"
            coords = "    ".join(
                f"{axis} {1000 * x:z.2f}"
                for axis, x in zip("XYZ", sill(case.geometry["openings"][uid]), strict=True)
            )
            return f"{uid}    /    Sill centre in mm    /    {coords}"
        return f"Measured glazing    /    {len(changed)} changed panes    /    Refer to comparison.json"
    return f"{len(case.geometry['openings'])} panes    /    {case.optics['geometry']['net_glass_m2']:.3f} m2 net area"


def draw(book, view):
    case = view.case
    room = from_wkt(case.geometry["boundary"])
    frame = fit(room.bounds, width=218, height=160, centre=(142, 178))
    sheet = book.start(view, frame)
    head(
        sheet,
        book,
        "ALTERNATIVE MINUS BASELINE   /   lx" if view.delta else case.name + "    /    WORKPLANE    /    lx",
    )
    sheet.fit_text(37, 270.5, _caption(book, view), 228, 2.4, source=book.source, calculated=True)
    data = samples(book, view)
    source = book.source if view.delta else case.readings_hash
    pattern.draw(sheet, data, source)
    _shell(sheet, room, source)
    _panes(sheet, case.geometry, book.cases[0].geometry if view.delta else None)
    legend.draw(sheet, data, view.delta, source)
    _notes(sheet, book, view)
    if view.delta:
        indices = _extremes(book, sheet)
        schedule.change(sheet, book, indices)
    else:
        schedule.stats(sheet, case)
    return book.finish(
        view, sheet, "SIGNED LOCAL CHANGE" if view.delta else "REFINED GRID   /   " + case.name
    )
