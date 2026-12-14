"""Recover missing boundary links only on a closed, fully accounted IFC storey.

The analysis uses wall solids with their door and window subtractions suppressed.
An enclosed plan component alone provides no occupancy, clear height or use.
"""

from collections import defaultdict
import math

import shapely as sh

from bsa.field import spaces
from . import ifc_faces

GRID = ifc_faces.GRID
SOURCE = "closed_wall_sections"
NOTE = "Wall exposure and window assignment inferred from closed sections. Confirm on site. IFC space boundaries were absent."


def partition(walls):
    """The unbounded component touches a padded analysis frame. Keep islands."""
    solid = sh.union_all([w["p"] for w in walls], grid_size=GRID)
    if solid.is_empty:
        return None, []
    left, bottom, right, top = solid.bounds
    frame = sh.box(left - 1, bottom - 1, right + 1, top + 1)
    free = sh.difference(frame, solid, grid_size=GRID)
    cells = []
    outside = None
    for part in sh.get_parts(free):
        if part.intersects(frame.boundary):
            outside = part
        else:
            cells.append(sh.normalize(part))
    if outside is None:
        raise ValueError("Open component of wall section missing")
    return outside, sorted(cells, key=lambda p: (*p.bounds, p.area, p.wkb))


def contact(a, b):
    return sh.intersection(a, b, grid_size=GRID)


def candidates(cells, walls):
    tree = sh.STRtree([w["p"] for w in walls])
    rows = []
    for cell in cells:
        refs = sorted(
            walls[i]["guid"]
            for i in tree.query(cell)
            if contact(walls[i]["p"], cell.boundary).length > GRID
        )
        rows.append(
            dict(area_m2=cell.area, wkt=cell.wkt, walls=refs, holes=len(cell.interiors))
        )
    return rows


def pair(rooms, cells):
    if not rooms or len(rooms) != len(cells):
        raise ValueError("Closed cells and declared spaces differ in count")
    tree = sh.STRtree(cells)
    assigned = {}
    for room in rooms:
        p = room["p"]
        matches = [
            int(i)
            for i in tree.query(p)
            if sh.equals(sh.set_precision(p, GRID), cells[i])
        ]
        if (
            len(matches) != 1
            or matches[0] in assigned
            or p.geom_type != "Polygon"
            or p.interiors
        ):
            raise ValueError("No unique full wall enclosure for " + room["guid"])
        assigned[matches[0]] = room
    return assigned


def lines(g):
    if g.geom_type == "LineString":
        coords = list(g.coords)
        for a, b in zip(coords, coords[1:]):
            if math.dist(a, b) > GRID:
                yield a, b
    elif g.geom_type in ("MultiLineString", "GeometryCollection"):
        for member in g.geoms:
            yield from lines(member)


def opposite(wall, shared, outside, adjacent):
    """Require parallel contact across the wall, never an exposed wall end."""
    exposed = contact(wall.boundary, outside.boundary)
    peers = sh.union_all(adjacent, grid_size=GRID).boundary if adjacent else None
    internal = contact(wall.boundary, peers) if peers is not None else sh.LineString()
    kinds = set()
    for a, b in lines(shared):
        d = math.dist(a, b)
        dx, dy = (b[0] - a[0]) / d, (b[1] - a[1]) / d

        def project(p):
            return (p[0] - a[0]) * dx + (p[1] - a[1]) * dy

        def offset(p):
            return (p[0] - a[0]) * dy - (p[1] - a[1]) * dx

        matches = []
        mitre = False
        for kind, face in [("EXTERNAL", exposed), ("INTERNAL", internal)]:
            for u, v in lines(face):
                if abs(offset(u)) <= GRID or abs(offset(u) - offset(v)) > 2 * GRID:
                    continue
                left, right = sorted((project(u), project(v)))
                span = min(right, d) - max(left, 0)
                if span <= GRID:
                    continue
                # Reject a tangential neighbour and an unrelated return of a bent wall.
                t = max(left, 0) + span / 2
                start = (a[0] + t * dx, a[1] + t * dy)
                end = (start[0] + offset(u) * dy, start[1] - offset(u) * dx)
                if not wall.buffer(2 * GRID).covers(sh.LineString((start, end))):
                    continue
                matches.append((kind, span))
                if (
                    kind == "EXTERNAL"
                    and wall.equals(wall.convex_hull)
                    and len(wall.exterior.coords) == 5
                ):
                    # In a mitred return the complete opposite face can be
                    # shifted along the wall. Prove both complete sides.
                    sides = list(lines(wall.boundary))
                    mitre = any({a, b} == set(side) for side in sides) and any(
                        {u, v} == set(side) for side in sides
                    )
        if not matches or len({k for k, _ in matches}) != 1:
            raise ValueError("Ambiguous opposite face or unaccounted wall span")
        kind = matches[0][0]
        if (
            kind == "EXTERNAL"
            and abs(sum(span for _, span in matches) - d) > 4 * GRID
            and not mitre
        ):
            raise ValueError("Partial exterior wall exposure")
        kinds.add(kind)
    if len(kinds) != 1:
        raise ValueError("Mixed wall exposure")
    return kinds.pop()


def recover(walls, rooms, windows, cells, outside, hosts, external):
    assigned = pair(rooms, cells)
    verified = {
        i: dict(wall_boundaries=[], exterior_windows=[], boundary_source=SOURCE)
        for i in assigned
    }
    faces = defaultdict(dict)
    for w in walls:
        p = w["p"]
        guid = w["guid"]
        touching = {
            i: seg
            for i, cell in enumerate(cells)
            if (seg := contact(p, cell.boundary)).length > GRID
        }
        for i, seg in touching.items():
            r = assigned[i]
            if (
                w["z"] > r["z"] + GRID
                or w["z"] + w["h"] < r["z"] + r["h"] - GRID
                or not w.get("prismatic", False)
            ):
                raise ValueError("Full-height constant wall section required " + guid)
            kind = opposite(p, seg, outside, [cells[j] for j in touching if j != i])
            if external.get(guid) is not None and external[guid] != (
                kind == "EXTERNAL"
            ):
                raise ValueError("Wall exposure conflicts with IsExternal " + guid)
            verified[i]["wall_boundaries"].append(
                dict(
                    wall=guid,
                    kind="INFERRED",
                    boundary=kind,
                    source=SOURCE,
                    relationship=None,
                    contact_m=seg.length,
                )
            )
            faces[guid][i] = (kind, seg)
    for i, cell in enumerate(cells):
        references = verified[i]["wall_boundaries"]
        if abs(sum(b["contact_m"] for b in references) - cell.length) > 4 * GRID:
            raise ValueError("Incomplete or overlapping perimeter coverage")
        references.sort(key=lambda x: x["wall"])
    for opening in windows:
        key = opening["guid"]
        host = hosts.get(key)
        if not host or host not in faces or opening["section"] != "void":
            raise ValueError("Missing unique filled wall opening " + key)
        width = spaces.frame(opening["p"])[0]
        matches = [
            (i, kind, contact(opening["p"], seg).length)
            for i, (kind, seg) in faces[host].items()
            if contact(opening["p"], seg).length > GRID
        ]
        if (
            len(matches) != 1
            or matches[0][1] != "EXTERNAL"
            or abs(matches[0][2] - width) > 4 * GRID
        ):
            raise ValueError("Window needs one full exterior face " + key)
        i = matches[0][0]
        room = assigned[i]
        if (
            opening["z"] < room["z"] - GRID
            or opening["z"] + opening["h"] > room["z"] + room["h"] + GRID
        ):
            raise ValueError("Glazing crosses the space height " + key)
        verified[i]["exterior_windows"].append(key)
    for row in verified.values():
        row["exterior_windows"].sort()
    return {r["guid"]: verified[i] for i, r in assigned.items()}


def resolve(rows, rooms, storeys, hosts, external, prismatic):
    """Never edit a declared, partial or contradictory set of relationships."""
    floors = spaces.parse(dict(elements=rows))
    findings = {}
    for floor, level in storeys.items():
        elements = floors.get(floor, [])
        spaces_here = [e for e in elements if e["category"] == "area"]
        missing = [
            r["guid"] for r in spaces_here if not rooms[r["guid"]]["has_boundaries"]
        ]
        if spaces_here and not missing:
            continue
        if any(s.get("section") == "footprint" for s in spaces_here):
            findings[floor] = dict(
                storey=level["name"],
                status="review",
                unresolved=sorted(missing),
                reason="Check vertical profile of FootPrint-only spaces before boundary inference.",
            )
            continue
        if len(missing) != len(spaces_here):
            findings[floor] = dict(
                storey=level["name"],
                status="review",
                unresolved=sorted(missing),
                reason="Partial storey boundary export. Preserve declared relationships.",
            )
            continue
        walls = [
            dict(w, prismatic=w["guid"] in prismatic)
            for w in elements
            if w["kind"] == "WALL"
        ]
        windows = [e for e in elements if e["kind"] == "WINDOW"]
        if not walls:
            if missing:
                findings[floor] = dict(
                    storey=level["name"],
                    status="review",
                    unresolved=sorted(missing),
                    reason="No walls assigned to the storey",
                )
            continue
        # An indicative section is enough for a review-only shell. Never promote
        # the resulting footprints to actual spaces without source evidence.
        if spaces_here:
            cut = spaces_here[0]["z"] + spaces_here[0]["h"] / 2
        elif level["z"] is not None:
            cut = level["z"] + 1.2
        else:
            findings[floor] = dict(
                storey=level["name"], status="review", reason="No storey placement"
            )
            continue
        active = [w for w in walls if w["z"] < cut < w["z"] + w["h"]]
        outside, cells = partition(active)
        result = dict(
            storey=level["name"],
            status="review",
            reference_z_m=cut,
            walls=len(active),
            candidates=candidates(cells, active),
            basis="Mid-height wall footprints active at the section level. Verify vertical variation and omitted partitions.",
        )
        findings[floor] = result
        if not spaces_here:
            result["reason"] = "No space identities, uses or heights confirmed"
            continue
        try:
            if not all(r["z"] < cut < r["z"] + r["h"] for r in spaces_here):
                raise ValueError("No common room section")
            if len(active) != len(walls):
                raise ValueError("Check partial or offset wall heights")
            links = recover(
                active, spaces_here, windows, cells, outside, hosts, external
            )
        except ValueError as exc:
            result.update(reason=str(exc), unresolved=sorted(missing))
            continue
        for guid, record in links.items():
            rooms[guid].update(record)
        result.update(status="inferred", matched=len(links), basis=NOTE)
    return findings
