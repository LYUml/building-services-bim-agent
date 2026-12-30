"""Move native office plan labels into clear room areas using the measured HVAC bounds."""
import math


def door_boxes(openings):
    """Paper coordination only. Reserve a width-square centred on each native door axis."""
    for opening in openings:
        if opening["category"] == "OST_Doors":
            x, y = opening["xyz_mm"][:2]
            half = opening["width_mm"] / 2
            yield [x-half, y-half, x+half, y+half]


def reserve(notes, rooms, elements, openings=()):
    """Screen two-line 1:50 office labels in model mm. Preserve their actual leader endpoints."""
    import numpy as np
    import shapely
    from shapely import LineString, Point, Polygon, box
    from bsa.textalloc.overlap_functions import non_overlapping_with_boxes

    zones = {}
    for room in rooms:
        rings = sorted(room["loops_mm"], key=lambda r: Polygon(r).area, reverse=True)
        zones[room["id"]] = Polygon(rings[0], rings[1:])
    occupied = list(door_boxes(openings))
    for member in elements:
        if member.get("bounds_mm"):
            low, high = member["bounds_mm"]
            occupied.append([low[0], low[1], high[0], high[1]])
    if not occupied:
        return []
    leaders, report = [], []
    # Equipment outlets are the most constrained anchors. Reserve their space first.
    def order(note):
        return (not note["key"].startswith("equipment-"), "leader_mm" not in note, -len(note["text"]), note["key"])
    for note in sorted(notes, key=order):
        key = note["key"]
        anchor = note.get("leader_mm", note["xy_mm"])
        if key.startswith("equipment-"):
            candidates = [p for p in zones.values() if p.covers(Point(anchor))]
            boundary = candidates[0] if len(candidates) == 1 else None
        else:
            boundary = zones.get(int(key.rsplit("-", 1)[1]))
        if boundary is None:
            report.append(dict(key=key, status="pending", reason="ambiguous_room"))
            continue
        # Conservative working envelopes for this template, verified on the exported plots.
        width = 120 + 100*max(map(len, note["text"].splitlines()))
        height = 470
        x0, y0, x1, y1 = boundary.bounds
        # Avoid walls, ticks and hosted families, with a 1.5 mm paper gap.
        possible = [(x, y-height, x+width, y)
                    for x in np.arange(x0+150, x1-width-100, 100)
                    for y in np.arange(y1-160, y0+height+100, -100)]
        if possible:
            coords = np.array(possible)
            coords = coords[non_overlapping_with_boxes(np.array(occupied), coords, 75, 75)]
            coords = coords[shapely.covers(boundary, shapely.box(*coords.T))]
            if leaders:
                coords = coords[~shapely.intersects(shapely.union_all(leaders), shapely.box(*coords.T))]
        else:
            coords = []
        def cost(row):
            left, bottom, right, top = row
            mid = ((left+right)/2, (bottom+top)/2)
            if "leader_mm" not in note:
                return math.dist(mid, anchor)
            near = left if anchor[0] < left else right
            return math.dist((near, mid[1]), anchor) + .3*math.dist(mid, anchor)
        chosen = None
        for row in sorted(coords, key=cost):
            left, bottom, right, top = map(float, row)
            if "leader_mm" in note:
                near = left if anchor[0] < left else right
                line = LineString([anchor, (near, (top+bottom)/2)])
                if any(line.crosses(l) for l in leaders):
                    continue
                if any(line.intersects(box(*b)) and not box(*b).covers(Point(anchor)) for b in occupied):
                    continue
                leaders.append(line)
            chosen = [left, bottom, right, top]
            break
        if chosen is None:
            report.append(dict(key=key, status="pending", reason="no_clear_box"))
            x, y = note["xy_mm"]
            occupied.append([x,y-height,x+width,y])
        else:
            note["xy_mm"] = [chosen[0], chosen[3]]
            occupied.append(chosen)
            report.append(dict(key=key, status="pass", reserved_mm=chosen))
    return report


def exported_boxes(drawing, elements, notes, openings=()):
    """Measure text frames on the AutoCAD export in this template's model-space mm."""
    from collections import Counter
    from ezdxf import bbox
    from shapely import box

    expected = Counter(line for note in notes for line in note["text"].splitlines())
    labels = list(drawing.modelspace().query("MTEXT"))
    if not labels or Counter(t.plain_text() for t in labels) != expected:
        raise ValueError("Reopened office note lines differ from the planned inventory")
    obstacles = [(e["id"], box(*e["bounds_mm"][0][:2], *e["bounds_mm"][1][:2]))
                 for e in elements if e.get("bounds_mm")]
    doors = [box(*b) for b in door_boxes(openings)]
    overlaps, frames = [], []
    for text in labels:
        extent = bbox.extents([text])
        if not extent.has_data or min(extent.size.x, extent.size.y) <= 0:
            raise ValueError("Missing AutoCAD text extent")
        frame = box(extent.extmin.x, extent.extmin.y, extent.extmax.x, extent.extmax.y)
        members = [id_ for id_, shape in obstacles if shape.intersection(frame).area > 0]
        neighbours = [h for h, b in frames if b.intersection(frame).area > 0]
        door_overlap = any(frame.intersection(b).area > 0 for b in doors)
        if members or neighbours or door_overlap:
            overlaps.append(dict(handle=text.dxf.handle, text=text.plain_text(),
                                 element_ids=members, other_lines=neighbours, door_zone=door_overlap))
        frames.append((text.dxf.handle, frame))
    return dict(lines=len(labels), bounded_members=len(obstacles), door_zones=len(doors), overlaps=overlaps,
                status="fail" if overlaps else "pass")
