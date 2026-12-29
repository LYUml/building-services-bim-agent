"""A short circuit key for crowded plans with one complete duct detail per room."""

from dataclasses import replace

from shapely import LineString, Polygon

from ..readback.envelopes import corners
from ..readback.footprints import polygon
from ..readback.groups import groups
from ..sheet_templates import printable
from ..sheet_templates.canvas import text_width
from .tables import quantity

LEFT, RIGHT = 233, 325
TOP = 269


def _match(items, graph, rooms):
    devices = [e for e in items if e.role == "equipment" and e.box]
    runs = [e for e in items if e.role == "duct" and len(graph[e.uid]) == 2]
    terminals = [e for e in items if e.role == "terminal" and e.box and len(e.ports) == 1]
    if len(items) != 5 or (len(devices), len(runs), len(terminals)) != (1, 2, 2):
        return None
    unit = devices[0]
    if len(unit.ports) != 2 or set(graph[unit.uid]) != {e.uid for e in runs}:
        return None
    ends = {p.ports[0].service: p for p in terminals}
    if set(ends) != {"supply_air", "return_air"}:
        return None
    for e in runs:
        if len(e.axis_m) != 2 or len(e.ports) != 2:
            return None
        services = {p.service for p in e.ports}
        if len(services) != 1 or not services <= ends.keys():
            return None
        if ends[next(iter(services))].uid not in graph[e.uid]:
            return None
    # A concave room can contain every insertion point while the duct crosses a recess.
    traces = [LineString(e.axis_m) for e in runs]
    traces.extend(Polygon(corners(e)) for e in (unit, *terminals))
    candidates = [room for room, foot in rooms if all(foot.covers(p) for p in traces)]
    if len(candidates) != 1:
        return None
    room = candidates[0]
    if not room.number or len(room.number) > 8 or not printable(room.number):
        return None
    return dict(
        uid=room.uid,
        number=room.number,
        unit=unit.uid,
        supply=ends["supply_air"].uid,
        return_air=ends["return_air"].uid,
        runs=sorted(r.uid for r in runs),
    )


def prepare(model, frame, schedule):
    if (
        not model.architecture
        or any(not room.loops_m for room in model.spaces)
        or schedule["interfaces"]
        or frame.scale < 75
        or not 1 <= len(model.spaces) <= 8
    ):
        return frame
    x0, _, x1, _ = frame.bounds
    if (x1 - x0) * 1000 / frame.scale > 186:
        return frame
    rooms = [(s, polygon(s, z_tolerance_m=1e-5)[0]) for s in model.spaces]
    owners = {e.uid: e for e in model.elements}
    graph, clusters = groups(model, owners=owners, services={"return_air", "supply_air"})
    rows = []
    for cluster in clusters:
        row = _match([owners[k] for k in sorted(cluster)], graph, rooms)
        if not row:
            return frame
        rows.append(row)
    if (
        len(rows) != len(rooms)
        or len({r["uid"] for r in rows}) != len(rooms)
        or len({r["number"] for r in rows}) != len(rooms)
    ):
        return frame
    schedule["room_circuits"] = sorted(rows, key=lambda r: r["number"])
    # Shift only the plotted window. Native model-space coordinates stay intact.
    return replace(frame, left=frame.left + 42 * frame.scale)


def draw(sheet, schedule):
    rows = schedule.get("room_circuits")
    if not rows:
        return
    refs = {d["uid"]: d for d in schedule["terminals"] + schedule["equipment"]}
    sizes = {s["uid"]: s for s in schedule["rooms"]}
    pages = {d: v["page"] for v in schedule["details"] for d in v["ducts"]}
    step = min(22, 144 / len(rows))
    base = TOP - 17 - step * len(rows)
    txt = sheet.text
    sheet.path([(LEFT, TOP), (RIGHT, TOP), (RIGHT, base), (LEFT, base)], "BSA-RULE", closed=True)
    txt(LEFT + 2.5, TOP - 5.7, "ROOM CIRCUIT INDEX", 2.8, bold=True)
    txt(RIGHT - 2.5, TOP - 5.5, "SHEET", 2.12, align="right", bold=True)
    sheet.line((LEFT, TOP - 8), (RIGHT, TOP - 8), "BSA-RULE")
    txt(LEFT + 2.5, TOP - 13.6, "SA   SUPPLY        RA   RETURN        Q   SA FLOW (L/s)", 2.02)
    for j, row in enumerate(rows):
        details = sorted({pages[k] for k in row["runs"]})
        row["sheets"] = details
        y = TOP - 17 - step * j
        sheet.line((LEFT, y), (RIGHT, y), "BSA-RULE")
        key = row["uid"]
        room = sizes[key]
        unit, supply, ret = (refs[row[k]] for k in ("unit", "supply", "return_air"))
        txt(LEFT + 2.5, y - 5.0, row["number"], 2.5, source=key, bold=True)
        name = (room.get("name") or "ROOM").upper()
        if not printable(name) or text_width(name, 2.1, True) > 44:
            name = "SEE ROOM SCHEDULE"
        txt(LEFT + 24, y - 4.9, name, 2.1, source=key, bold=True)
        txt(RIGHT - 2.5, y - 5.0, " / ".join(f"{p:02d}" for p in details), 2.4, align="right", bold=True)
        txt(LEFT + 2.5, y - 10.2, "UNIT  " + unit["ref"], 2.1, source=unit["uid"])
        ref = unit["box"]["reference"] or unit["mark"] or "SEE SCHEDULE"
        if not printable(ref) or text_width(ref, 2.1) > 36:
            ref = "SEE SCHEDULE"
        txt(LEFT + 24, y - 10.2, ref, 2.1, source=unit["uid"])
        txt(LEFT + 2.5, y - 15.3, "SA   " + supply["ref"], 2.1, source=supply["uid"])
        txt(LEFT + 24, y - 15.3, "RA   " + ret["ref"], 2.1, source=ret["uid"])
        txt(
            RIGHT - 2.5,
            y - 15.3,
            "Q    " + quantity(supply["flow_l_s"]),
            2.1,
            source=supply["uid"],
            align="right",
        )
