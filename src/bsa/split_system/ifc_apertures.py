"""Reconcile duplicate exterior links and explicitly glazed doors for heat balance only."""

from collections import defaultdict

import shapely as sh
from shapely.ops import nearest_points

from bsa.field import spaces
from .opening_policy import (
    allocation as allocation,
    apply as apply,
    check_face as check_face,
)
from .space_boundaries import GRID


def incidence(data):
    """Identify candidate conflicts using the actual opening and every room on the floor."""
    owners = defaultdict(list)
    for guid, room in data["rooms"].items():
        for tag in room.get("exterior_windows", []) + room.get("exterior_doors", []):
            owners[tag].append(guid)
    targets = {tag for tag, links in owners.items() if len(links) > 1}
    targets.update(
        tag for room in data["rooms"].values() for tag in room.get("exterior_doors", [])
    )
    if not targets:
        return {}
    elements = {e["guid"]: e for e in data["elements"]}
    result = {}
    for guid in sorted(targets):
        row = result[guid] = dict(declared=sorted(owners[guid]), status="review")
        opening = elements.get(guid)
        if opening:
            row["kind"] = opening["kind"]
        if (
            not opening
            or opening.get("section") != "void"
            or opening.get("kind") not in ("WINDOW", "DOOR")
        ):
            row["reason"] = "Check the filled opening and host"
            continue
        p = sh.from_wkt(opening["wkt"])
        if p.geom_type != "Polygon" or p.is_empty or not p.is_valid or p.interiors:
            row["reason"] = "Check the opening outline"
            continue
        width, depth, dx, dy = spaces.frame(p)
        if not width > depth + GRID or abs(p.area - width * depth) > 2 * GRID * (
            width + depth
        ):
            row["reason"] = "No unique rectangular opening axis"
            continue
        contacts = {}
        for tag, room in data["rooms"].items():
            if room["floor"] != opening["floor"] or tag not in elements:
                continue
            bottom = max(opening["z"], room["z"])
            top = min(opening["z"] + opening["h"], room["z"] + room["height_m"])
            if top - bottom <= GRID:
                continue
            shape = sh.from_wkt(elements[tag]["wkt"])
            if p.distance(shape) > GRID:
                continue
            length = sh.intersection(shape.boundary, p, grid_size=GRID).length
            if length > GRID:
                contacts[tag] = dict(length_m=length, height_m=top - bottom)
        row.update(
            kind=opening["kind"],
            contacts=contacts,
            width_m=width,
            opening_m2=width * opening["h"],
        )
        if len(contacts) != 1 or not contacts.keys() <= set(owners[guid]):
            row["reason"] = "Require one declared space at the opening"
            continue
        tag = next(iter(contacts))
        pt = p.centroid
        inside = nearest_points(sh.from_wkt(elements[tag]["wkt"]), pt)[0]
        a, b = pt.x - inside.x, pt.y - inside.y
        offset = a * dy - b * dx
        if (
            abs(abs(offset) - depth / 2) > 2 * GRID
            or abs(a * dx + b * dy) > 2 * GRID
            or contacts[tag]["height_m"] < opening["h"] - 2 * GRID
            or contacts[tag]["length_m"] > width + 2 * GRID
        ):
            row["reason"] = "Check opening centre and room height"
            continue
        sign = 1 if offset > 0 else -1
        row.update(
            status="single_contact",
            owner=tag,
            east=sign * dy,
            north=-sign * dx,
            center=[pt.x, pt.y],
            id=opening["id"],
        )
    return result
