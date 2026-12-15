"""Keep editable floor labels inside clear room regions and preserve leader targets."""

import math
from ezdxf.fonts import fonts
import shapely as sh

from .air_design_placement import footprint, polygon
from .textalloc.candidates import generate_candidates


def positions(anchor, w, h, room):
    x, y = anchor
    # Prefer a short left/right leader. Other directions give a congested room options.
    yield x - w / 2, y + h / 2
    if room:
        for dx in (-125, 125, -210, 210, 0):
            for dy in (0, 140, -140, 240, -240):
                yield x - w / 2 + dx, y + h / 2 + dy
    for r in (550, 850, 1200, 1650, 2200, 3000):
        for a in (x + r, x - r - w):
            for dy in (0, -r / 2, r / 2, -r, r):
                yield a, y + h / 2 + dy
    for a, _, _, b in generate_candidates(
        w, h, x, y, 180, 180, 3400, 3400, 280, 0, None
    ):
        yield float(a), float(b)


def layout(work, inventory, order, ink_tree=None):
    """Plan in model millimetres. The exported font extents are checked separately."""
    rooms = {r["id"]: polygon(r) for r in inventory["rooms"]}
    if any(v is None for v in rooms.values()):
        raise ValueError("Room boundaries required for the annotation layout")
    target = next(
        r["id"] for r in inventory["rooms"] if r["uid"] == order["terminal"]["room_uid"]
    )
    symbols = inventory["elements"] + inventory.get("plan_obstructions", [])
    # A projected door box includes the whole swing, even behind the hinge.
    # Penalize it without forcing room numbers across several walls.
    soft = {
        i
        for i, e in enumerate(symbols)
        if e.get("category") in {"OST_Doors", "OST_PlumbingFixtures"}
    }
    objects = [footprint(e) for e in symbols]
    obstacles = sh.STRtree(objects)
    available = sh.STRtree(list(rooms.values()))
    identifiers = list(rooms)
    occupied = []
    font = fonts.make_font("arial.ttf", cap_height=87.5)
    work["label_regions"] = {str(k): v.wkt for k, v in rooms.items()}
    for note in sorted(
        work["notes"], key=lambda n: (not n["key"].startswith("terminal-"), n["key"])
    ):
        key = note["key"]
        tag = key.startswith("terminal-")
        room = key.startswith("room-")
        anchor = note.get("leader_mm", note["xy_mm"])
        owner = (
            target
            if tag
            else int(key.split("-")[-1])
            if room or key.startswith("duct-in-room-")
            else None
        )
        lines = note["text"].splitlines()
        width = math.ceil(max(font.text_width(t) for t in lines) * 1.30)
        height = len(lines) * 150
        candidates = []
        for a, b in positions(anchor, width, height, room):
            rectangle = sh.box(a - 55, b - height - 55, a + width + 55, b + 55)
            if ink_tree is not None and len(
                ink_tree.query(rectangle, predicate="intersects")
            ):
                continue
            sources = available.query(rectangle, predicate="within")
            if len(sources) == 0 or any(
                rectangle.intersects(other) for other in occupied
            ):
                continue
            choices = [identifiers[i] for i in sources]
            source = owner if owner in choices else min(choices)
            if tag and source != target:
                continue
            centre = (a + width / 2, b - height / 2)
            if not room and a - 100 < anchor[0] < a + width + 100:
                continue
            needs_leader = not room or source != owner
            leader = None
            if needs_leader:
                near = (a if anchor[0] < a else a + width, centre[1])
                leader = sh.LineString([anchor, near])
                if key.startswith("duct-in-room-") and leader.length < 750:
                    continue
                if tag and not rooms[target].covers(leader):
                    continue
                if any(leader.distance(other) < 40 for other in occupied):
                    continue
            overlaps = {
                i: rectangle.intersection(objects[i]).area
                for i in obstacles.query(rectangle)
            }
            ink = sum(area for i, area in overlaps.items() if i not in soft)
            light = sum(area for i, area in overlaps.items() if i in soft)
            if (ink or light) and tag:
                continue
            reach = math.dist(centre, anchor)
            penalty = 0
            if leader:
                penalty = sum(
                    leader.intersection(objects[i]).length
                    for i in obstacles.query(leader)
                    if not objects[i].covers(sh.Point(anchor))
                )
            # Crossing a room boundary is a last resort for a cramped room label.
            cost = (
                ink > 0,
                source != owner if owner is not None else False,
                ink,
                reach + 2 * penalty + 500 * light / rectangle.area,
                abs(b - height / 2 - anchor[1]),
            )
            candidates.append((cost, (a, b), source, rectangle, leader))
        if not candidates:
            raise ValueError("No clear room region for plan label " + key)
        _, pt, region, frame, line = min(candidates, key=lambda row: row[0])
        note.update(xy_mm=list(pt), region=str(region))
        occupied.append(frame)
        if line:
            note["leader_mm"] = anchor
            occupied.append(line)


def terminal_line(lines, note, block, region, scale):
    """Read the leader shaft at the native endpoint, excluding the short arrow wings."""
    start = sh.Point(note["leader_mm"])
    paths = [
        g
        for g in lines
        if g.length > 3.5 * scale
        and min(start.distance(sh.Point(c)) for c in g.coords) < 0.1
    ]
    if len(paths) != 1 or not region.covers(paths[0]):
        raise ValueError("Expected one in-room DWG leader at the ordered terminal")
    path = paths[0]
    end = max((sh.Point(c) for c in path.coords), key=start.distance)
    if end.distance(block) > 6 * scale:
        # Revit may leave a horizontal landing between text and shaft.
        joins = [
            g
            for g in lines
            if g is not path
            and any(end.distance(sh.Point(c)) < 0.1 for c in g.coords)
            and g.distance(block) <= 6 * scale
            and region.covers(g)
        ]
        if len(joins) != 1:
            raise ValueError("Detached DWG terminal leader")
        path = sh.union_all([path, joins[0]])
    return path


def check_export(model, labels, notes, regions, scale):
    """Measure the AutoCAD-exported text independently of the allocation estimate."""
    from .cad_text_layout import text_box
    from . import storey_plan_ink

    ink, _ = storey_plan_ink.read(model, notes)

    entities = list(model.query("TEXT MTEXT"))
    frames = []
    shafts = []
    for note in notes:
        x, y = note["xy_mm"]
        boxes = []
        for line, value in enumerate(note["text"].splitlines()):
            hits = [
                e
                for e, (u, v, t) in zip(entities, labels, strict=True)
                if t == value
                and abs(x - u) < 0.25 * scale
                and -scale * (6 * line + 3) < v - y < scale
            ]
            if len(hits) != 1:
                raise ValueError(
                    "Missing or ambiguous editable plan label " + note["key"]
                )
            boxes.append(sh.box(*text_box(hits[0])))
        block = sh.union_all(boxes).envelope
        region = sh.from_wkt(regions[note["region"]])
        if not region.covers(block) or any(block.intersects(other) for other in frames):
            raise ValueError(
                "DWG label overlaps a boundary or another note " + note["key"]
            )
        frames.append(block)
        if len(ink.query(block, predicate="intersects")):
            raise ValueError("DWG label obscures projected linework " + note["key"])
        if note["key"].startswith("terminal-"):
            lines = [
                sh.LineString([e.dxf.start.xy, e.dxf.end.xy])
                for e in model.query("LINE")
                if e.dxf.layer == hits[0].dxf.layer
            ]
            shafts.append((block, terminal_line(lines, note, block, region, scale)))
    if any(p.intersects(f) for tag, p in shafts for f in frames if f is not tag):
        raise ValueError("DWG terminal leader crosses other annotation")
