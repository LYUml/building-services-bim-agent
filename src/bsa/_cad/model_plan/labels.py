"""Place plan labels after indexing and share duct anchors with enlarged views."""

from collections import Counter
from math import hypot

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


def annotate(sheet, schedule, *, obstacles, markers, sections, rooms):
    labels = Labels(sheet, obstacles)
    for row, p, colour, outline in markers:
        labels.place(row["uid"], p, row["ref"], layer=colour, priority=True, outline=outline)
    _sections(labels, schedule["runs"], sections)
    for uid, p, label, name, shape in rooms:
        if schedule.get("room_circuits"):
            labels.place(uid, p, label.removeprefix("R "), layer="BSA-INK", h=2.30, priority=True, room=shape)
            continue
        if name and printable(name) and len(name) <= 36:
            if labels.place(uid, p, label + "\n" + name.upper(), layer="A-TAG", h=2.05, room=shape):
                continue
            labels.gaps.pop()
        labels.place(uid, p, label, layer="A-TAG", h=2.15, room=shape)
    schedule["labels"] = labels.placed
    schedule["issues"].extend(labels.gaps)
