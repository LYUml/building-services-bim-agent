"""Measure the triangulated optical envelope against the actual room and openings."""

from math import dist, fsum, isclose

from shapely import Polygon, from_wkt, union_all

from ..readback.prism_faces import surfaces

DISTANCE_M = 1e-6
AREA_M2 = 1e-6


def _project(role, loop, vertices):
    """Use wall chainage and absolute z, or plan x and y on horizontal faces."""
    a, b = loop[:2]
    if role != "wall":
        if any(abs(point[2] - a[2]) > DISTANCE_M for point in vertices):
            raise ValueError("Optical triangle outside the horizontal face plane")
        return Polygon([p[:2] for p in vertices])
    length = dist(a, b)
    dx, dy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    points = []
    for x, y, z in vertices:
        if abs((x - a[0]) * dy - (y - a[1]) * dx) > DISTANCE_M:
            raise ValueError("Optical triangle outside the wall plane")
        points.append(((x - a[0]) * dx + (y - a[1]) * dy, z))
    return Polygon(points)


def _measure(role, loop, triangles, target, label):
    patches = [_project(role, loop, triangle) for triangle in triangles]
    if not patches or any(not p.is_valid or p.area <= 0 for p in patches):
        raise ValueError("Missing or degenerate optical triangles on " + label)
    merged = union_all(patches)
    overlap = abs(fsum(p.area for p in patches) - merged.area)
    difference = target.symmetric_difference(merged).area
    if overlap > AREA_M2 or difference > AREA_M2:
        raise ValueError("Optical coverage or overlap differs on " + label)
    return dict(
        triangles=len(patches),
        area_m2=merged.area,
        overlap_m2=overlap,
        symmetric_difference_m2=difference,
    )


def measure(geometry, faces, glazing):
    """Index opaque meshes by prism face, clear meshes by original pane UID."""
    shape = from_wkt(geometry["boundary"])
    floor = geometry["floor_m"]
    shell = list(surfaces(shape, floor, floor + geometry["height_m"]))
    windows = geometry["openings"]
    if faces.keys() != set(range(len(shell))) or glazing.keys() != windows.keys():
        raise ValueError("Optical meshes differ from measured faces or windows")
    opaque, clear = [], {}
    for index, (role, loop) in enumerate(shell):
        panel = _project(role, loop, loop)
        gross = panel.area
        for uid, window in windows.items():
            if window["face"] != index:
                continue
            aperture = _project(role, loop, window["polygon_m"])
            if (
                role != "wall"
                or not panel.contains(aperture)
                or not isclose(aperture.area, window["area_m2"], abs_tol=AREA_M2, rel_tol=0)
            ):
                raise ValueError("Inconsistent measured aperture on " + uid)
            clear[uid] = dict(face=index, **_measure(role, loop, glazing[uid], aperture, uid))
            panel = panel.difference(aperture)
        record = _measure(role, loop, faces[index], panel, f"face {index}")
        opaque.append(dict(face=index, role=role, gross_m2=gross, **record))
    if clear.keys() != windows.keys():
        raise ValueError("Unplaced aperture in optical geometry")
    return dict(
        faces=opaque,
        windows=clear,
        triangles=sum(r["triangles"] for r in (*opaque, *clear.values())),
        net_glass_m2=fsum(r["area_m2"] for r in clear.values()),
        opaque_m2=fsum(r["area_m2"] for r in opaque),
    )
