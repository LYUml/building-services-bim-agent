"""Use IFC physical wall references to close the measured space perimeter."""

import math

from .space_boundaries import (
    GRID as GRID,
    partitions as partitions,
    edges as edges,
)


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
