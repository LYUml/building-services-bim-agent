"""Use IFC physical wall references to close the measured space perimeter."""

import math
import shapely as sh

# Only snap calculation coordinates to a micron. Do not shrink window or wall checks.
GRID = 1e-6


def walls(room):
    return sorted(
        [
            dict(
                relationship=b.GlobalId,
                wall=b.RelatedBuildingElement.GlobalId,
                boundary=b.InternalOrExternalBoundary,
                kind=b.PhysicalOrVirtualBoundary,
            )
            for b in (room.BoundedBy or ())
            if b.RelatedBuildingElement and b.RelatedBuildingElement.is_a("IfcWall")
        ],
        key=lambda t: t["relationship"],
    )


def quantities(room, area_unit):
    """Preserve distinct declared areas where the project uses unprefixed square metres."""
    values = {}
    for link in room.IsDefinedBy or ():
        if not link.is_a("IfcRelDefinesByProperties"):
            continue
        q = link.RelatingPropertyDefinition
        if not q.is_a("IfcElementQuantity") or q.Name not in (
            "BaseQuantities",
            "Qto_SpaceBaseQuantities",
        ):
            continue
        for t in q.Quantities:
            if not t.is_a("IfcQuantityArea") or t.Name not in (
                "GrossFloorArea",
                "NetFloorArea",
            ):
                continue
            u = t.Unit or area_unit
            if (
                not u
                or not u.is_a("IfcSIUnit")
                or u.Name != "SQUARE_METRE"
                or u.Prefix
                or not math.isfinite(t.AreaValue)
                or t.AreaValue <= 0
            ):
                continue
            values.setdefault(t.Name, []).append(dict(step=t.id(), m2=t.AreaValue))
    return values


def partitions(room, index, links):
    if not links:
        raise ValueError("Missing IFC wall boundaries for " + room["id"])
    by_wall = {}
    for ref in links:
        key = ref["wall"]
        kind = ref["boundary"]
        inferred = (
            ref["kind"] == "INFERRED" and ref.get("source") == "closed_wall_sections"
            and ref.get("relationship") is None and ref.get("contact_m", 0)>GRID
        )
        if (ref["kind"] != "PHYSICAL" and not inferred) or kind not in ("INTERNAL", "EXTERNAL"):
            raise ValueError("Unresolved physical wall boundary for " + room["id"])
        if by_wall.setdefault(key, kind) != kind:
            raise ValueError("Conflicting wall exposure for " + room["id"])
    result = []
    for key, kind in by_wall.items():
        wall = index.get(key)
        if (
            not wall
            or wall["kind"] != "WALL"
            or wall["z"] > room["z"] + GRID
            or wall["z"] + wall["h"] < room["z"] + room["h"] - GRID
        ):
            raise ValueError("Check full-height IFC boundary wall " + key)
        result.append((wall["p"], kind == "EXTERNAL", key))
    return result


def edges(a, b, parts):
    """Split at wall transitions. Each interval must have exactly one exposure."""
    edge = sh.LineString([a, b])
    runs = []
    for face, external, wall in parts:
        shared = sh.intersection(edge, face, grid_size=GRID)
        for part in sh.get_parts(shared):
            if part.length <= GRID:
                continue
            first, last = [
                edge.project(sh.Point(p)) for p in (part.coords[0], part.coords[-1])
            ]
            left, right = sorted((first, last))
            runs.append((left, right, external, wall))
    result = []
    end = 0
    for left, right, external, wall in sorted(runs):
        if abs(left - end) > 2 * GRID:
            raise ValueError("Gap or overlap along boundary wall " + wall)
        if result and result[-1]["out"] == external:
            result[-1]["b"] = list(edge.interpolate(right).coords[0])
        else:
            result.append(
                dict(
                    a=list(a if not result else result[-1]["b"]),
                    b=list(edge.interpolate(right).coords[0]),
                    out=external,
                    glass=0.0,
                )
            )
        end = right
    if not result or abs(end - edge.length) > 2 * GRID:
        raise ValueError("Incomplete physical IFC wall coverage")
    result[-1]["b"] = list(b)
    return result
