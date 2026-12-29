"""Render connected owners at their original coordinates and tag every visible duct."""

from math import hypot

from shapely.geometry import Point

from ..model_plan.interfaces import draw_markers
from ..model_plan.labels import Labels
from ..model_plan.symbols import draw_connections, draw_run, symbol
from .reference import CROP, dimensions, floor


def _tag(labels, row, geometry):
    trace, radius = geometry
    uid, ref = row["uid"], row["ref"]
    if trace.geom_type == "Point":
        return labels.place(uid, tuple(trace.coords[0]), ref, layer="M-TAG", offset=radius)
    for f in (0.5, 0.35, 0.65, 0.2, 0.8, 0.1, 0.9):
        centre = trace.interpolate(f, normalized=True)
        a = trace.interpolate(f - 0.02, normalized=True)
        b = trace.interpolate(f + 0.02, normalized=True)
        length = hypot(b.x - a.x, b.y - a.y)
        if length < 1e-6:
            continue
        normal = (-(b.y - a.y) / length, (b.x - a.x) / length)
        if labels.place(uid, (centre.x, centre.y), ref, layer="M-TAG", h=2.4, offset=radius, normal=normal):
            return True
        labels.gaps.pop()
    labels.gaps.append(dict(uid=uid, label=ref, reason="no_clear_duct_tag"))
    return False


def draw(sheet, model, schedule, view):
    obstacles, issues = [], []
    rooms = floor(sheet, model, schedule, obstacles)
    selected = set(view["owners"])
    terminals = [r for r in schedule["terminals"] if r["uid"] in selected]
    equipment = [r for r in schedule["equipment"] if r["uid"] in selected]
    devices = terminals + equipment
    ducts = [r for r in schedule["inlets"] if r["uid"] in selected]
    spacing = dimensions(sheet, terminals)
    axes = {}
    for item in sorted(model.elements, key=lambda e: e.uid):
        if item.uid not in selected:
            continue
        if item.role in ("duct", "flex_duct"):
            axes[item.uid] = draw_run(sheet, item, obstacles, issues)
        elif item.role in ("equipment", "fitting", "accessory"):
            draw_connections(sheet, item, obstacles)
    markers = []
    for row in devices:
        if not row["origin_m"]:
            issues.append(dict(uid=row["uid"], reason="missing_symbol_location"))
            continue
        p = sheet.frame.paper(row["origin_m"])
        colour = "BSA-ALERT" if row.get("status") == "fail" else "M-NODE"
        symbol(sheet, p, "target_l_s" in row, row["uid"], colour)
        obstacles.append(Point(p).buffer(3.1))
        markers.append((row, p, colour))
    interfaces = [r for r in schedule["interfaces"] if r["uid"] in selected]
    draw_markers(sheet, interfaces, obstacles, issues)

    labels = Labels(sheet, obstacles, region=CROP)
    tagged = []
    # The shortest runs have the fewest available anchor points.
    for row in sorted(ducts, key=lambda r: (axes[r["uid"]][0].length, r["ref"])):
        if _tag(labels, row, axes[row["uid"]]):
            tagged.append(row["ref"])
    for row, p, colour in markers:
        labels.place(row["uid"], p, row["ref"], layer=colour, priority=True)
    for uid, p, label, shape in rooms:
        if not labels.place(uid, p, label, layer="A-TAG", room=shape):
            labels.gaps.pop()
            if not labels.place(uid, p, label.splitlines()[0], layer="A-TAG", room=shape):
                labels.gaps.pop()
                issues.append(dict(uid=uid, reason="see_room_on_plan"))
    if sorted(r["ref"] for r in ducts) != view["refs"]:
        raise ValueError("Duct table and selected geometry differ")
    return (
        dict(
            labels=labels.placed,
            issues=issues + labels.gaps,
            dimensions=spacing,
            tagged=sorted(tagged),
            unplaced=sorted(set(view["refs"]) - set(tagged)),
        ),
        ducts,
        devices,
    )
