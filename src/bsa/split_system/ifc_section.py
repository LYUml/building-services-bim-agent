"""Plan sections for the HVAC survey. Source pins are in upstream.json.

assemble, filled_opening and box_polygon adapted from ifc2plan (MIT).
Copyright (c) 2024 Burak Yildiz
Copyright (c) 2026 Data Refinery Lab
See ifc2plan.LICENSE.
"""

import numpy as np
import shapely as sh


def assemble(rings):
    """Use whole-ring containment and parity. Keep islands inside a void."""
    tree = sh.STRtree(rings)
    depth = [0] * len(rings)
    parent = [None] * len(rings)
    for i, ring in enumerate(rings):
        for j in tree.query(ring):
            j = int(j)
            if j == i:
                continue
            if rings[j].equals(ring):
                raise ValueError("Duplicate section ring")
            if rings[j].area <= ring.area or not rings[j].contains(ring):
                continue
            depth[i] += 1
            if parent[i] is None or rings[j].area < rings[parent[i]].area:
                parent[i] = j
    result = []
    for i, ring in enumerate(rings):
        if depth[i] % 2:
            continue
        holes = [
            rings[k].exterior.coords
            for k in range(len(rings))
            if parent[k] == i and depth[k] == depth[i] + 1
        ]
        holes.extend(interior.coords for interior in ring.interiors)
        poly = sh.Polygon(ring.exterior.coords, holes) if holes else ring
        if not poly.is_valid:
            raise ValueError("Invalid nested section ring")
        result.append(poly)
    return result


def filled_opening(element):
    voids = [
        rel.RelatingOpeningElement for rel in (getattr(element, "FillsVoids", None) or ())
        if rel.RelatingOpeningElement is not None
    ]
    if len(voids) > 1:
        raise ValueError("Ambiguous filled openings")
    return voids[0] if voids else None


def box_polygon(polygons):
    box = sh.union_all(polygons).minimum_rotated_rectangle
    if not isinstance(box, sh.Polygon) or box.is_empty:
        raise ValueError("Missing opening envelope")
    return box


def section(mesh, height):
    """Cut the triangles in SI metres. Never hull a room or fill a courtyard."""
    import trimesh

    edges = trimesh.intersections.mesh_plane(mesh, [0, 0, 1], [0, 0, height])
    if not len(edges):
        raise ValueError("Empty section")
    paths = sh.union_all(sh.linestrings(edges[:, :, :2]), grid_size=1e-6)
    parts, cuts, dangles, invalid = sh.polygonize_full(sh.get_parts(paths))
    if not invalid.is_empty or cuts.length + dangles.length > 1e-5:
        raise ValueError("Section has open or invalid edges")
    rings = [sh.Polygon(p.exterior) for p in sh.get_parts(parts)]
    footprint = sh.union_all(assemble(rings)).simplify(1e-6)
    if not footprint.is_valid or footprint.area < 1e-5:
        raise ValueError("Unusable section area")
    return footprint


def geometry(settings, obj, *, representation=None):
    import ifcopenshell.geom as geom
    import trimesh

    if not obj.Representation:
        raise ValueError("No saved body or filled opening")
    shape = geom.create_shape(settings, obj, representation) if representation is not None else geom.create_shape(settings, obj)
    vertices = np.asarray(shape.geometry.verts).reshape(-1, 3)
    faces = np.asarray(shape.geometry.faces).reshape(-1, 3)
    if not len(faces) or not np.isfinite(vertices).all():
        raise ValueError("Empty or non-finite mesh")
    return trimesh.Trimesh(vertices=vertices, faces=faces, process=False)


def body(settings, product, *, constant_walls=None):
    opening = filled_opening(product)
    obj = opening or product
    mesh = geometry(settings,obj)
    vertices = mesh.vertices
    low, high = mesh.bounds[:, 2]
    h = high - low
    if h <= 1e-5:
        raise ValueError("No vertical extent")
    p = section(mesh, low + h / 2)
    if constant_walls is not None and product.is_a("IfcWall"):
        # Require both ends of every vertical generator. Reject sloping ends,
        # intermediate changes in profile and skewed wall faces.
        ends = np.isclose(vertices[:, 2], low, rtol=0, atol=1e-6)
        tops = np.isclose(vertices[:, 2], high, rtol=0, atol=1e-6)
        def points(mask):
            return set(map(tuple, vertices[mask, :2].round(6)))
        if (np.all(ends | tops) and points(ends) == points(tops)
                and all(abs(n[2]) < 1e-8 or abs(n[2]) > 1 - 1e-8 for n in mesh.face_normals)):
            constant_walls.add(product.GlobalId)
    mode = "body"
    if opening:
        mode = "void"
    elif product.is_a("IfcDoor") or product.is_a("IfcWindow"):
        p = box_polygon([p])
        mode = "body envelope"
    return p, float(low), float(h), mode, obj.GlobalId
