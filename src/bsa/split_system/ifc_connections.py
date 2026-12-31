"""Audit vertical IFC connection surfaces in the coordinate frame of the space."""

import math

import numpy as np
import shapely as sh
from shapely import affinity

from .space_boundaries import (
    adopt as adopt,
    conflicts as conflicts,
    verify as verify,
)
from .ifc_faces import GRID, edges, partitions


def curtain(wall, settings, rotation):
    """Identify a bodyless aggregate consisting entirely of detached shading devices."""
    from ifcopenshell.util import element
    from .ifc_section import geometry

    def independent(obj):
        return not any(
            getattr(obj, name, None)
            for name in (
                "ProvidesBoundaries",
                "HasOpenings",
                "FillsVoids",
                "IsNestedBy",
                "ConnectedTo",
                "ConnectedFrom",
                "HasCoverings",
                "HasProjections",
            )
        )

    if wall.Representation or not independent(wall):
        return None
    parents = wall.ContainedInStructure
    if len(parents) != 1:
        return None
    level = parents[0].RelatingStructure
    parts = element.get_parts(wall)
    if not level.is_a("IfcBuildingStorey") or not parts:
        return None
    result = {}
    for part in parts:
        if (
            not part.is_a("IfcShadingDevice")
            or not independent(part)
            or part.IsDecomposedBy
            or len(part.Decomposes) != 1
            or part.ContainedInStructure
            or not part.GlobalId
            or part.GlobalId in result
        ):
            return None
        try:
            solid = geometry(settings, part)
            bounds = sh.MultiPoint(solid.vertices[:, :2]).convex_hull
            low, high = map(float, solid.bounds[:, 2])
        except (RuntimeError, ValueError, sh.errors.GEOSException):
            return None
        if bounds.area <= GRID**2 or high - low <= GRID:
            return None
        result[part.GlobalId] = dict(
            step=part.id(),
            low_m=low,
            high_m=high,
            wkt=affinity.rotate(bounds, rotation, origin=(0, 0)).wkt,
        )
    return dict(
        guid=wall.GlobalId,
        step=wall.id(),
        floor="F" + str(level.id()),
        parts=result,
        scope="Shading components only. No glazing, solar reduction, penetration or installation credit.",
    )


def surface(link, matrix, scale, rotation):
    """Vertical, uniformly extruded straight profiles only. Return SI plan segments."""
    from ifcopenshell.util.placement import get_axis2placement

    product = link.RelatedBuildingElement
    virtual = link.PhysicalOrVirtualBoundary == "VIRTUAL"
    if not (
        virtual
        and link.InternalOrExternalBoundary == "INTERNAL"
        and (product is None or product.is_a("IfcVirtualElement"))
        or not virtual
        and product
        and product.is_a("IfcWall")
        and link.PhysicalOrVirtualBoundary == "PHYSICAL"
        and link.InternalOrExternalBoundary in ("EXTERNAL", "INTERNAL")
    ):
        raise ValueError("Unsupported wall or virtual connection")
    connection = link.ConnectionGeometry
    form = getattr(connection, "SurfaceOnRelatingElement", None)
    if not form or not form.is_a("IfcSurfaceOfLinearExtrusion"):
        raise ValueError("No linear extrusion in the space frame")
    profile = form.SweptCurve
    if not (
        profile.is_a("IfcArbitraryOpenProfileDef") and profile.Curve.is_a("IfcPolyline")
    ):
        raise ValueError("Missing straight profile")
    transform = matrix @ get_axis2placement(form.Position) if form.Position else matrix
    direction = np.asarray(form.ExtrudedDirection.DirectionRatios)
    if direction.shape != (3,) or not np.linalg.norm(direction):
        raise ValueError("Invalid sweep direction")
    shift = (
        (transform[:3, :3] @ direction / np.linalg.norm(direction)) * form.Depth * scale
    )
    points = np.asarray([p.Coordinates for p in profile.Curve.Points])
    if points.ndim != 2 or points.shape[1] != 2 or len(points) < 2:
        raise ValueError("Expected a planar open profile")
    xyz = (points @ transform[:3, :2].T + transform[:3, 3]) * scale
    if (
        not np.isfinite(xyz).all()
        or not np.isfinite(shift).all()
        or np.ptp(xyz[:, 2]) > GRID
        or math.hypot(*shift[:2]) > GRID
        or abs(shift[2]) <= GRID
    ):
        raise ValueError("The boundary is not a vertical strip")
    wire = affinity.rotate(sh.LineString(xyz[:, :2]), rotation, origin=(0, 0))
    if not wire.is_simple or wire.length <= GRID:
        raise ValueError("Degenerate profile")
    low, high = sorted([float(xyz[0, 2]), float(xyz[0, 2] + shift[2])])
    return dict(
        relationship=link.GlobalId,
        surface_step=form.id(),
        wall=None if virtual else product.GlobalId,
        boundary=link.InternalOrExternalBoundary,
        kind=link.PhysicalOrVirtualBoundary,
        low_m=low,
        high_m=high,
        wkt=wire.wkt,
    )


def read(item, scale, rotation):
    from ifcopenshell.util.placement import get_local_placement

    links = [
        link
        for link in item.BoundedBy or ()
        if link.PhysicalOrVirtualBoundary == "VIRTUAL"
        or link.RelatedBuildingElement
        and link.RelatedBuildingElement.is_a("IfcWall")
    ]
    if (
        not links
        or not item.ObjectPlacement
        or not item.ObjectPlacement.is_a("IfcLocalPlacement")
    ):
        return None
    try:
        matrix = get_local_placement(item.ObjectPlacement)
        strips = [surface(b, matrix, scale, rotation) for b in links]
    except (
        ValueError,
        AttributeError,
        TypeError,
        IndexError,
        RecursionError,
        RuntimeError,
        sh.errors.GEOSException,
    ):
        return None
    return sorted(strips, key=lambda part: part["relationship"])


def inspect(model, rooms, rows, scale, rotation):
    """Try explicit surfaces only where the linked wall projections leave gaps."""
    from collections import defaultdict

    scene = defaultdict(dict)
    for row in rows:
        if row["category"] == "area" or row["kind"] == "WALL":
            scene[row["floor"]][row["guid"]] = dict(row, p=sh.from_wkt(row["wkt"]))
    for guid, record in rooms.items():
        links = record.get("wall_boundaries", [])
        if not links or any(link["kind"] != "PHYSICAL" for link in links):
            continue
        floor = scene[record["floor"]]
        room = floor[guid]
        if room["p"].geom_type != "Polygon" or room["p"].interiors:
            continue
        try:
            physical = partitions(room, floor, links)
            coords = list(room["p"].exterior.coords)
            for a, b in zip(coords, coords[1:]):
                edges(a, b, physical)
        except (ValueError, sh.errors.GEOSException):
            strips = read(model.by_guid(guid), scale, rotation)
            if not strips:
                continue
            try:
                _, proof = verify(room, floor, links, strips)
            except (ValueError, sh.errors.GEOSException) as error:
                record["connection_review"] = dict(status="review", reason=str(error))
            else:
                record["connection_review"] = dict(status="covered", **proof)
