"""Show the two possible service hands looking from the return toward the supply."""

from math import atan2, degrees, dist

import shapely as sh
from bsa.readback.section_plane import Plane
from bsa.sheet_templates.canvas import Frame
from bsa.sheet_templates.views import arrow
from shapely.affinity import affine_transform

from .common import begin, close, label, sheet_number, table
from .details import caption, hatch
from .projection import strokes


def _section(level, c):
    unit = level.elements[c["supply"]["source"]]
    supply = level.elements[c["supply"]["end"]]
    ret = level.elements[c["return_air"]["source"]]
    plane = Plane.through(unit.origin_m, supply.origin_m)
    length = dist(ret.origin_m, supply.origin_m)
    for scale in (20, 25, 50, 75, 100):
        if (length + max(supply.box.size_m[0], ret.box.size_m[0])) * 1000 <= 131 * scale:
            return unit, plane, length, scale
    raise ValueError("Room service allocation outside supported scales")


def _slice(sheet, level, c, hand, record, plane, unit, x, length):
    left = hand == "left"
    k = 1000 / sheet.frame.scale
    y = 183
    window = sh.box(x - 67, 131, x + 67, 240)
    u, v = plane.direction
    px, py = plane.origin
    shift = (u * k, v * k, -v * k, u * k, x - (u * px + v * py) * k, y - (-v * px + u * py) * k)

    def project(geometry):
        return affine_transform(geometry, shift)

    def outline(shape, layer, source, *, dashed=False):
        list(strokes(sheet, shape.boundary, layer, source, window, dashed=dashed))

    panels = record["scenarios"][hand] if record else {}
    status = (
        "PROFILE REQUIRED"
        if not record
        else ("CLEAR IN MODEL" if all(p["clear_in_model"] for p in panels.values()) else "HOLD")
    )
    caption(
        sheet,
        x - 73,
        254,
        "L" if left else "R",
        hand.upper() + " HAND     /     " + status,
        "B panel to the " + ("left" if left else "right") + " when facing the supply."
        if panels
        else "No verified hatch geometry for this equipment.",
    )
    outline(project(level.profiles[c["room"]]), "A-WALL", c["room"])
    for e in level.geometry.fabric:
        if e.kind in ("wall", "column") and e.bottom < unit.origin_m[2] < e.top:
            outline(project(e.footprint), "A-WALL", e.uid)
    active = level.supply_ids
    for key in sorted(set(c["members"]) | active):
        extent = level.geometry.allocations[key]
        p = project(extent.footprint)
        if not window.intersects(p):
            continue
        if key in active:
            outline(p, "M-OA-JOINT" if level.elements[key].role == "fitting" else "M-OA-DUCT", key)
        else:
            outline(p, "M-RC-EQPM", key)
            item = level.elements[key]
            if item.role == "terminal":
                pts = list(p.exterior.coords)
                sheet.line(pts[0], pts[2], "M-RC-EQPM", key)
                if item.ports[0].service == "supply_air":
                    sheet.line(pts[1], pts[3], "M-RC-EQPM", key)
            elif item.role == "duct":
                a, b = p.centroid.coords[0]
                arrow(sheet, (a - 3, b), (a + 3, b), "M-AIR", key, 1.65)
    for name, panel in panels.items():
        shape = sh.Polygon(panel["xy_m"])
        local = project(shape)
        if not window.covers(local):
            raise ValueError("Service panel outside the section view")
        outline(local, "M-HATCH", unit.uid, dashed=name == "A")
        free = local
        for uid in panel["overlaps"]:
            extent = level.geometry.allocations.get(uid)
            if extent is None:
                extent = next(p for p in level.geometry.fabric if p.uid == uid)
            hit = local.intersection(project(extent.footprint))
            free = free.difference(hit)
            outline(hit, "M-HOLD", uid)
            hatch(sheet, hit, uid, "M-HOLD", 1.25)
        # Keep lettering outside the case edge and the neighbouring OA envelopes.
        available = free.intersection(project(level.profiles[c["room"]]))
        for key in active:
            available = available.difference(project(level.geometry.allocations[key].footprint))
        available = available.difference(
            project(level.geometry.allocations[unit.uid].footprint).boundary.buffer(0.8)
        )
        if not available.is_empty and available.area > 36:
            clear = sh.maximum_inscribed_circle(available, tolerance=0.08)
            if clear.length >= 3.6:
                ax, ay = clear.coords[0]
                sheet.text(
                    ax, ay - 1.3, name, 2.85, layer="M-HATCH", bold=True, align="center", source=unit.uid
                )
    span = length * k / 2
    base = y - level.elements[c["supply"]["end"]].box.size_m[1] * k / 2
    sheet.dim((x - span, base), (x + span, base), 121 - base, decimals=1, source=unit.uid)
    return status


def _row(hand, name, row):
    a, b, c, d = row["xy_m"]
    size = sorted(round(1000 * x) for x in (dist(a, b), dist(b, c)))
    margin = row["minimum_edge_mm"]
    return (
        hand.upper(),
        name,
        " x ".join(map(str, size)),
        f"{margin:.1f}" if margin is not None else "OUTSIDE",
        "CLEAR" if row["clear_in_model"] else "HOLD",
        ", ".join(row["overlaps"]) or ("-" if row["inside_room"] else "Room boundary"),
    )


def draw(book, view):
    level = book.level
    c = level.circuits[view.zone]
    record = level.access[view.zone]
    unit, plane, length, scale = _section(level, c)
    frame = Frame(scale, 0, 0, (0, 0, 0.42 * scale, 0.297 * scale))
    sheet = begin(
        book, view, "INDOOR UNIT  /  " + unit.uid, frame=frame, subtitle="ALTERNATIVE SERVICE HANDS"
    )
    sheet.line((172, 114), (172, 263))
    for x, hand in ((90, "left"), (254, "right")):
        _slice(sheet, level, c, hand, record, plane, unit, x, length)
    rows = (
        [_row(hand, key, r) for hand, items in record["scenarios"].items() for key, r in items.items()]
        if record
        else [
            (hand, "-", "UNCONFIRMED", "-", "HOLD", "No reviewed access profile for this unit")
            for hand in ("LEFT", "RIGHT")
        ]
    )
    table(
        sheet,
        15,
        107,
        (31, 25, 46, 44, 37, 131),
        "01   /   SERVICE PANELS    -    ACCESS ASSUMPTIONS REQUIRE SITE CONFIRMATION",
        ("HAND", "PANEL", "SIZE mm", "ROOM EDGE mm", "RESULT", "OBSTRUCTION"),
        rows,
        8,
    )
    label(
        sheet,
        15,
        51,
        "PLAN ROTATED TO THE AIR PATH. RETURN ON THE LEFT, SUPPLY ON THE RIGHT. DIMENSION BETWEEN TERMINAL CENTRES.",
        313,
        2.24,
        bold=True,
    )
    note = (
        "A is dashed. B is solid. Hatching marks an overlap. The two hands are alternatives."
        if record
        else "No hand or panel is assigned until the service provisions are resolved."
    )
    label(sheet, 15, 42, note, 310, 2.25)
    angle = degrees(atan2(plane.direction[1], plane.direction[0])) % 360
    z = unit.origin_m[2]
    return close(
        book,
        view,
        sheet,
        view.zone[-2:],
        "Indoor service access",
        "Room allocation   " + view.zone,
        [
            (
                "ROOM  /  " + view.zone,
                [
                    c["indoor"],
                    "Return    " + c["return_air"]["source"],
                    "Supply    " + c["supply"]["end"],
                    f"RC flow    {c['supply']['flow_l_s']:g} L/s",
                    "Plan    " + sheet_number(book, "101"),
                ],
            ),
            (
                "VIEW GEOMETRY",
                [
                    f"Unit axis    {z:+.3f} m",
                    f"From +X    {angle:.2f} deg CCW",
                    f"Supply run    {c['supply']['length_m'] * 1000:.1f} mm",
                    f"Return run    {c['return_air']['length_m'] * 1000:.1f} mm",
                    "Check final connection positions.",
                ],
            ),
            (
                "ACCESS BASIS",
                [
                    "DB68-08131A-03 pp. 7 and 10",
                    "Plasterboard void under 0.5 m.",
                    "Check hand and ceiling build-up.",
                    "Confirm panel removal on site.",
                    "Verify supports and drain fall.",
                ]
                if record
                else [
                    "No product check available.",
                    "Verify hand and opening dimensions.",
                    "Confirm installation clearance.",
                ],
            ),
        ],
        [("101", (338, 249, 412, 289))],
    )
