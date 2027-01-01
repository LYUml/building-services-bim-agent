"""Drafting checks on device tags, in drawing millimetres at the plotted scale."""

import math
import json
import re
import ezdxf
from ezdxf import bbox
import shapely as sh

from bsa import drawing_document
from bsa.annotation_layout import choose
from bsa.cad_text_layout import text_box
from bsa.textalloc.candidates import generate_candidates


def lines_or_box(e):
    if e.dxftype() == "LINE":
        return sh.LineString([e.dxf.start.xy, e.dxf.end.xy])
    if e.dxftype() == "LWPOLYLINE":
        pts = list(e.get_points("xy"))
        return sh.LineString(pts + pts[:1] if e.closed else pts)
    if e.dxftype() in ("TEXT", "DIMENSION"):
        box = bbox.extents([e])
        if box.has_data:
            return sh.box(box.extmin.x, box.extmin.y, box.extmax.x, box.extmax.y)
    return None


def tag(e, sheet):
    mark = "[SURTO]" if sheet.get("number", "").startswith("M-1") else "[ZUO]"
    if e.dxftype() != "TEXT" or not re.fullmatch(mark + "[0-9]{3,}", e.dxf.text):
        return False
    # Schedule cells repeat identifiers in a separate column.
    return (
        (e.dxf.insert.x - sheet["window"][0]) / sheet["scale"] < 458
        if e.dxf.layer == "H-TEXT"
        else e.dxf.layer == "H-NOTE"
        and (e.dxf.insert.x - sheet["window"][0]) / sheet["scale"] < 513
    )


def conflicts(ms, sheet):
    """Independent modelspace test including leaders and actual font boxes."""
    entries = [(e, lines_or_box(e)) for e in ms]
    tree = sh.STRtree([g for _, g in entries])
    bad = []
    for e, g in entries:
        if tag(e, sheet):
            hits = tree.query(g.buffer(0.4 * sheet["scale"]), predicate="intersects")
            if any(entries[i][0] is not e for i in hits):
                bad.append(e.dxf.text)
    return bad


def partition_index(entities):
    return sh.STRtree(
        [
            lines_or_box(e)
            for e in entities
            if e.dxf.layer in ("A-WALL", "A-GLAZ", "A-DOOR")
        ]
    )


def crossing_leaders(ms):
    """Read back architectural linework independently of the label generator."""
    walls = partition_index(ms)
    return [
        e.dxf.handle
        for e in ms
        if e.dxf.layer == "H-NOTE"
        and e.dxftype() == "LINE"
        and len(walls.query(lines_or_box(e), predicate="intersects"))
    ]


def verify_export(file, sheet, expected):
    ms = ezdxf.readfile(file).modelspace()
    found = [e.dxf.text for e in ms if tag(e, sheet)]
    if sorted(found) != sorted(expected):
        raise ValueError("Missing or duplicated device tag on " + sheet["number"])
    bad = conflicts(ms, sheet)
    if bad:
        raise ValueError(
            "Tag overlaps reopened linework on "
            + sheet["number"]
            + " / "
            + ", ".join(bad)
        )
    links = crossing_leaders(ms)
    if links:
        raise ValueError(
            "Leaders cross architectural lines on "
            + sheet["number"]
            + " / "
            + ", ".join(links)
        )
    return len(found)


def section_tags(doc, below):
    """Check the plotted label box against the actual section before host issue."""
    sheet = doc["sheet"]
    preview, _ = drawing_document.author(json.loads(json.dumps(doc, allow_nan=False)))
    bad = conflicts(preview.modelspace(), sheet)
    if not bad:
        return doc
    for item in doc["entities"]:
        if item["id"] in below and item["text"] in bad:
            item["insert"] = below[item["id"]]
    revised, _ = drawing_document.author(json.loads(json.dumps(doc, allow_nan=False)))
    if remaining := conflicts(revised.modelspace(), sheet):
        raise ValueError("No clear section tag position for " + ", ".join(remaining))
    return doc


def _caption(dimension):
    """Measure the centred text in its own axes, then rotate the box back."""
    label, = (part for part in dimension.virtual_entities() if part.dxftype() == "MTEXT")
    angle = label.get_rotation()
    label.set_rotation(0)
    return sh.affinity.rotate(sh.box(*text_box(label)), angle, origin=tuple(label.dxf.insert.vec2))


def installation_dimensions(entities, scale, frame, *, content=None, placed=()):
    """Fit S/R dimensions after the tags, or check only the positions read back."""
    ink, notes, dimensions = list(placed), list(placed), []
    for e in entities:
        if e.dxftype() == "DIMENSION":
            dimensions.append(e)
            continue
        shape = lines_or_box(e)
        if shape is None:
            continue
        if e.dxftype() == "LWPOLYLINE" and e.closed and shape.is_ring and e.dxf.layer.startswith(("A-", "H-", "P-")):
            shape = sh.Polygon(shape)
        ink.append(shape)
        if e.dxftype() == "TEXT" or e.dxf.layer == "H-NOTE":
            notes.append(shape)
    obstacles, captions = sh.STRtree(ink), sh.STRtree(notes)
    gap = 0.65 * scale
    options = {}
    for i, dim in enumerate(dimensions):
        a, b = dim.dxf.defpoint2.vec2, dim.dxf.defpoint3.vec2
        normal = (b - a).normalize().orthogonal()
        offset = (dim.dxf.defpoint.vec2 - a).dot(normal)
        caption = _caption(dim)
        positions = [offset]
        if content is not None:
            item = content[dim.get_xdata("BSA_DRAWING")[0].value]
            positions[0] = item["distance"]
            # Keep a clear original. Otherwise try both sides in 1 mm paper steps.
            positions.extend(sorted(
                (sign * n * scale for sign in (-1, 1) for n in range(8, 49)),
                key=lambda d: (abs(d - offset), abs(d)),
            ))
        group = options[i] = []
        for distance in positions:
            shift = normal * distance
            edge = sh.LineString([a + shift, b + shift])
            label = sh.affinity.translate(caption, *(normal * (distance - offset)))
            # Reserve half the text height for the ticks and witness line overruns.
            ends = sh.MultiPoint(edge.coords).buffer(1.7 * scale)
            marks = sh.GeometryCollection([edge, label, ends])
            if len(obstacles.query(marks, predicate="dwithin", distance=gap)):
                continue
            path = sh.LineString([a, *edge.coords, b])
            if len(captions.query(path, predicate="dwithin", distance=gap)):
                continue
            occupied = sh.GeometryCollection([marks, path]).buffer(gap / 2)
            if frame.covers(occupied):
                group.append((distance, occupied))
                if len(dimensions) == 1:
                    break
    selected = choose(options)
    if selected is None:
        raise ValueError("No clear installation dimension position")
    if content is not None:
        for i, dim in enumerate(dimensions):
            content[dim.get_xdata("BSA_DRAWING")[0].value]["distance"] = selected[i]


def place(doc, anchors, *, dimension_area=None):
    """Retain clear equipment tags. Place other tags on nearby, clear leaders."""
    # Use the same JSON number types as the drawing-document interface.
    doc = json.loads(json.dumps(doc, allow_nan=False))
    native, _ = drawing_document.author(doc)
    sheet = doc["sheet"]
    s = sheet["scale"]
    x0, y0 = sheet["window"][:2]
    frame = sh.box(x0 + 12 * s, y0 + 88 * s, x0 + 505 * s, y0 + 510 * s)
    drawn = {
        e.get_xdata("BSA_DRAWING")[0].value: e
        for e in native.modelspace()
        if e.has_xdata("BSA_DRAWING")
    }
    fixed = {k: lines_or_box(e) for k, e in drawn.items() if k not in anchors}
    tree = sh.STRtree(list(fixed.values()))
    partitions = partition_index(drawn.values())
    content = {e["id"]: e for e in doc["entities"]}
    placed = []

    def crowded(g):
        return len(tree.query(g, predicate="intersects")) or any(
            w.intersects(g) for w in placed
        )

    for key, target_id in anchors.items():
        item = content[key]
        src = sh.Polygon(content[target_id]["points"])
        x, y = src.centroid.coords[0]
        old = text_box(drawn[key])
        a, b, u, v = old
        w, h = u - a, v - b
        first = sh.box(*old)
        centre = first.centroid
        # Do not hide a wall or a duct with a mask. Keep a clear band around the text.
        candidates = generate_candidates(
            w, h, x, y, 5 * s, 5 * s, 48 * s, 48 * s, 260, 0, None
        )

        def cost(row):
            i, j, r, t = row
            return math.hypot((i + r) * 0.5 - centre.x, (j + t) * 0.5 - centre.y)

        options = [old, *sorted(candidates, key=cost)]
        for rect in options:
            label = sh.box(*rect)
            keep = label.buffer(0.85 * s)
            if not frame.covers(keep) or crowded(keep):
                continue
            if src.covers(keep):
                leader = None
            else:
                if src.intersects(keep):
                    continue
                leader = sh.shortest_line(src, keep)
                if leader.length < 0.2 * s:
                    continue
                if len(partitions.query(leader, predicate="intersects")):
                    continue
                # Other tags and the leader cannot occlude one another.
                if any(leader.distance(g) < 0.65 * s for g in placed):
                    continue
            item["insert"] = [
                round(float(shift + new - pos), 5)
                for shift, new, pos in zip(
                    item["insert"], rect[:2], old[:2], strict=True
                )
            ]
            if leader:
                start, end = leader.coords
                doc["entities"].append(
                    dict(
                        id="leader:" + key,
                        kind="line",
                        layer="H-NOTE",
                        classification="design_target",
                        source=doc["source"],
                        start=list(start),
                        end=list(end),
                    )
                )
                placed.append(leader)
            placed.append(label)
            break
        else:
            raise ValueError("No clear position for label " + item["text"])
    if dimension_area is not None:
        installation_dimensions(
            (drawn[key] for key in fixed), s, dimension_area, content=content, placed=placed
        )
    return doc
