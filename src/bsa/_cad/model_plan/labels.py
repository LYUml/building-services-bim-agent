"""Place plan labels after indexing and share duct anchors with enlarged views."""

from collections import Counter
from copy import copy
from itertools import combinations, islice
from math import hypot

from shapely.geometry import LineString, Point, box

from ..sheet_templates import printable
from ..sheet_templates.canvas import text_width
from ..sheet_templates.labels import Labels


def place_duct(labels, uid, trace, text, radius, *, layer, h):
    """Try the middle of the run, then both sides, preferring perpendicular leaders."""
    for f in (0.5, 0.35, 0.65, 0.2, 0.8, 0.1, 0.9):
        centre = trace.interpolate(f, normalized=True)
        a = trace.interpolate(f - 0.02, normalized=True)
        b = trace.interpolate(f + 0.02, normalized=True)
        length = hypot(b.x - a.x, b.y - a.y)
        if length < 1e-6:
            continue
        # Reversing a branch's port order should not stagger otherwise aligned labels.
        nx, ny = -(b.y - a.y) / length, (b.x - a.x) / length
        normal = (-nx, -ny) if max((nx, ny), key=abs) < 0 else (nx, ny)
        if labels.place(uid, (centre.x, centre.y), text, layer=layer, h=h, offset=radius, normal=normal):
            return True
        labels.gaps.pop()
    return False


def _callouts(row, ref):
    """Retain the section and elevation ahead of a reference if space is tight."""
    z = row["centreline_z_m"]
    levels = (f"\nCL Z {z:.3f} m", "") if z is not None else ("",)
    for level in levels:
        for key in (ref, "") if ref else ("",):
            prefix = "  ".join(filter(None, (key, row.get("service"))))
            for gap in ("  ", "\n") if prefix else ("",):
                yield prefix + gap + row["section_mm"] + level, key, level


def _sections(labels, runs, sections):
    rows = {r["uid"]: r for r in runs}
    marks = Counter(r["mark"] for r in runs)
    for uid, line, radius in sections:
        row = rows[uid]
        ref, mark = row.get("ref"), row["mark"]
        if not ref and printable(mark) and marks[mark] == 1 and text_width(mark, 2.05) <= 28:
            ref = mark
        for value, keyed, level in _callouts(row, ref):
            if not place_duct(labels, uid, line, value, radius, layer="M-DIM", h=2.05):
                continue
            if ref and not keyed:
                labels.gaps.append(dict(uid=uid, label=ref, reason="duct_reference_in_schedule_only"))
            if row["centreline_z_m"] is not None and not level:
                labels.gaps.append(
                    dict(uid=uid, level_m=row["centreline_z_m"], reason="duct_level_in_schedule_only")
                )
            break
        else:
            full, _, _ = next(_callouts(row, ref))
            labels.gaps.append(dict(uid=uid, label=full, reason="no_clear_label_position"))


def _layout(sheet, schedule, obstacles, markers, sections, rooms, first=None):
    labels = Labels(sheet, obstacles)
    if first is not None:
        _sections(labels, schedule["runs"], [first])
    for row, p, colour, outline in markers:
        labels.place(row["uid"], p, row["ref"], layer=colour, priority=True, outline=outline)
    _sections(labels, schedule["runs"], [s for s in sections if s is not first])
    for uid, p, label, name, shape in rooms:
        if schedule.get("room_circuits"):
            labels.place(uid, p, label.removeprefix("R "), layer="BSA-INK", h=2.30, priority=True, room=shape)
            continue
        if name and printable(name) and len(name) <= 36:
            if labels.place(uid, p, label + "\n" + name.upper(), layer="A-TAG", h=2.05, room=shape):
                continue
            labels.gaps.pop()
        labels.place(uid, p, label, layer="A-TAG", h=2.15, room=shape)
    return labels


def _improves(old, new):
    # A shorter duct caption can lose its reference or elevation. Room names
    # can also disappear without a gap entry when only the room number fits.
    def missing(labels):
        return Counter((g["uid"], g["reason"]) for g in labels.gaps)

    if not missing(new) < missing(old):
        return False
    ducts = {g["uid"] for g in old.gaps if g["reason"].startswith("duct_")}
    texts = {r["uid"]: r["text"] for r in new.placed}
    if len(texts) != len(new.placed):
        return False
    for row in old.placed:
        before = " ".join(row["text"].split())
        after = " ".join(texts.get(row["uid"], "").split())
        if row["uid"] not in ducts and before != after:
            return False
        if f" {before} " not in f" {after} ":
            return False
    return True


def _clear(labels, start, sections, markers):
    """Check complete paper footprints, including the dots at duct leaders."""
    sheet = labels.sheet
    traces = {uid: (line, radius) for uid, line, radius in sections}
    symbols = {r["uid"]: (p, outline) for r, p, _, outline in markers}
    shapes = [(r["uid"], box(*r["bounds_mm"])) for r in labels.placed]

    def paper(p):
        return sheet.frame.paper((p[0] / 1000, p[1] / 1000))

    for row in sheet.rows[start:]:
        if row["layer"] != "M-LEADER":
            continue
        uid = row["source"]
        if row["kind"] == "line":
            area = LineString([paper(row["start"]), paper(row["end"])]).buffer(.22)
        else:
            area = Point(paper(row["center"])).buffer(row["radius"] / sheet.frame.scale)
        if not labels.viewport.covers(area):
            return False
        hits = labels.tree.query(area, predicate="intersects")
        if len(hits):
            # The buffered start can touch its own symbol or duct edge.
            if uid in traces:
                line, radius = traces[uid]
                own = [line.buffer(radius + .16, cap_style="flat")]
                if radius == .35:
                    own.append(line.buffer(.32))
            elif uid in symbols:
                p, outline = symbols[uid]
                own = [Point(p).buffer(3.1), outline]
            else:
                return False
            if any(not any(g is not None and labels.tree.geometries[i].equals(g) for g in own)
                   for i in hits):
                return False
        shapes.append((uid, area))
    return not any(a.intersects(b) for (uid, a), (other, b) in combinations(shapes, 2) if uid != other)


def annotate(sheet, schedule, *, obstacles, markers, sections, rooms):
    start = len(sheet.rows)
    labels = _layout(sheet, schedule, obstacles, markers, sections, rooms)
    missing = {g["uid"] for g in labels.gaps if g["reason"] in
               ("duct_reference_in_schedule_only", "duct_level_in_schedule_only")}
    # Retry one affected run at a time, without extending the candidate set.
    # Keep the original entity IDs and order when no strict improvement fits.
    for first in islice((s for s in sections if s[0] in missing), 4):
        candidate = copy(sheet)
        candidate.rows = sheet.rows[:start]
        trial = _layout(candidate, schedule, obstacles, markers, sections, rooms, first)
        if _improves(labels, trial) and _clear(trial, start, sections, markers):
            labels = trial
            sheet.rows[start:] = candidate.rows[start:]
            if not labels.gaps:
                break
    schedule["labels"] = labels.placed
    schedule["issues"].extend(labels.gaps)
