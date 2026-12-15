"""Audit vertical IFC connection surfaces in the coordinate frame of the space."""

import math

import numpy as np
import shapely as sh
from shapely import affinity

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


def conflicts(data, selected):
    """Retain the hold on the same floor and across all overlapping height bands."""
    if not data.get("shading_assemblies"):
        return []
    rooms = [data["rooms"][guid] for guid in selected]
    return [
        key
        for key, item in data["shading_assemblies"].items()
        if not rooms
        or any(
            room["floor"] == item["floor"]
            or any(
                min(room["z"] + room["height_m"], part["high_m"])
                >= max(room["z"], part["low_m"]) - GRID
                for part in item["parts"].values()
            )
            for room in rooms
        )
    ]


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


def verify(room, walls, links, strips):
    """Respect physical wall contacts and require complete, non-overlapping perimeter evidence."""
    checked = partitions(room, walls, links)
    declared = {k: outside for _, outside, k in checked}
    identities = {r["relationship"]: r["wall"] for r in links}
    if not strips or room["p"].geom_type != "Polygon" or room["p"].interiors:
        raise ValueError("Need a single perimeter and all declared surfaces")
    actual = sorted(row["relationship"] for row in strips if row["kind"] == "PHYSICAL")
    if actual != sorted(link["relationship"] for link in links):
        raise ValueError("Connection set differs from declared physical links")
    if len({r["relationship"] for r in strips}) != len(strips):
        raise ValueError("Duplicate connection identity")
    boundary = room["p"].boundary
    available = {
        key: wall["p"]
        for key, wall in walls.items()
        if wall["kind"] == "WALL"
        and wall["z"] <= room["z"] + GRID
        and wall["z"] + wall["h"] >= room["z"] + room["h"] - GRID
        and wall["p"].intersects(boundary)
    }
    covered = sh.union_all(list(available.values()), grid_size=GRID)
    parts = []
    returns = set()
    virtual_m = 0
    for strip in strips:
        key, owner = strip["relationship"], strip["wall"]
        line = sh.from_wkt(strip["wkt"])
        external = strip["boundary"] == "EXTERNAL"
        if (
            not math.isfinite(strip["low_m"])
            or not math.isfinite(strip["high_m"])
            or strip["low_m"] > room["z"] + GRID
            or strip["high_m"] < room["z"] + room["h"] - GRID
            or line.geom_type != "LineString"
            or not line.is_simple
            or line.length <= GRID
            or sh.difference(line, boundary, grid_size=GRID).length > 2 * GRID
        ):
            raise ValueError("Check the extent of the supplied connection " + key)
        if (
            strip["kind"] == "VIRTUAL"
            and strip["boundary"] == "INTERNAL"
            and owner is None
        ):
            if any(
                tag in declared
                and declared[tag]
                and sh.intersection(line, wall, grid_size=GRID).length > GRID
                for tag, wall in available.items()
            ):
                raise ValueError("Virtual segment overlaps an external wall " + key)
            virtual_m += line.length
        else:
            if (
                strip["kind"] != "PHYSICAL"
                or strip["boundary"] not in ("EXTERNAL", "INTERNAL")
                or identities.get(key) != owner
                or owner not in declared
                or declared[owner] != external
            ):
                raise ValueError("Connection does not match its wall")
            if sh.difference(line, covered, grid_size=GRID).length > 2 * GRID:
                raise ValueError("Unbacked physical connection " + key)
            if (
                owner not in available
                or sh.intersection(line, available[owner], grid_size=GRID).length
                <= GRID
            ):
                raise ValueError("Missing contact with the declared wall " + key)
            for tag, wall in available.items():
                if sh.intersection(line, wall, grid_size=GRID).length <= GRID:
                    continue
                if tag in declared and declared[tag] != external:
                    raise ValueError("Contradictory exposure " + key)
                elif tag not in declared:
                    returns.add(tag)
        parts.append((line, external, key))
    coords = list(room["p"].exterior.coords)
    for a, b in zip(coords, coords[1:]):
        edges(a, b, parts)
    return parts, dict(
        full_height=True,
        virtual_internal_m=virtual_m,
        wall_returns=sorted(returns),
        segments=strips,
        scope="Exposure in the space frame. A virtual segment supplies no wall, door, air transfer or separation.",
    )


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


def adopt(data, scope, cfg):
    """A heat balance convention needs an explicit source for each virtual contact."""
    if conflicts(data, scope):
        raise ValueError("Review shading device geometry on the affected storey")
    selected = {}
    for guid in scope:
        review = data["rooms"][guid].get("connection_review", {})
        if review.get("status") == "covered":
            selected[guid] = dict(review)
    virtual = {g for g, r in selected.items() if r["virtual_internal_m"]}
    policy = cfg.get("adiabatic_virtual", {})
    if not isinstance(policy, dict) or set(policy) != virtual:
        raise ValueError(
            "Confirm adiabatic_virtual basis for each affected space "
            + ", ".join(sorted(virtual))
        )
    for guid, note in policy.items():
        if (
            not isinstance(note, str)
            or not note.strip()
            or not note.isprintable()
            or len(note) > 240
        ):
            raise ValueError(
                "Specify the project basis for the virtual boundary assumption"
            )
        selected[guid]["adiabatic_assumption"] = note
    return selected
