"""Room, face-hosting and scoped vertical service-space checks in Revit millimetres."""
from shapely.geometry import Point, Polygon, box

from .air_checks import finding, finite


def polygon(face):
    raw = face.get("loops_mm",[])
    if not raw or any(len(ring)<3 or any(len(p)!=3 or not all(map(finite,p)) for p in ring) for ring in raw):
        return None
    rings = sorted(([p[:2] for p in ring] for ring in raw), key=lambda r:Polygon(r).area, reverse=True)
    shape = Polygon(rings[0], rings[1:]) if rings else None
    return shape if shape is not None and shape.is_valid and shape.area > 0 else None


def elevation(face):
    values = [p[2] for ring in face.get("loops_mm",[]) for p in ring if len(p)==3 and finite(p[2])]
    return values[0] if values and max(values)-min(values) <= 0.5 else None


def footprint(element):
    bounds = element.get("bounds_mm")
    if (not bounds or len(bounds) != 2 or any(len(p) != 3 or not all(map(finite,p)) for p in bounds)
            or any(a > b for a,b in zip(*bounds))):
        return None
    return box(*bounds[0][:2], *bounds[1][:2])


def placement(room, device, arch):
    mark = device["mark"]
    boundary, outline = polygon(room), footprint(device)
    floor, height = elevation(room), room.get("height_mm")
    if boundary is None or outline is None or floor is None or not finite(height):
        return [finding("device_in_room", "pending", [mark], reason="incomplete_room_or_device_geometry")]
    lo, hi = device["bounds_mm"]
    inside = boundary.buffer(0.5).covers(outline) and floor-0.5 <= lo[2] <= hi[2] <= floor+height+0.5
    rows = [finding("device_in_room", "pass" if inside else "fail", [mark], element=device["id"],
                    room_uid=room["uid"], bounds_mm=device["bounds_mm"], native_room_height_mm=height)]
    if device["category"] != "OST_DuctTerminal":
        return rows
    host = device.get("host_face")
    faces = [c for c in arch["ceilings"] if host == [arch["link_id"], c["id"]]]
    xyz = device.get("xyz_mm")
    candidates = [c for c in faces if xyz and polygon(c) is not None and polygon(c).buffer(0.5).covers(Point(xyz[:2]))]
    levels = [elevation(c) for c in candidates]
    status = ("pass" if any(z is not None and abs(xyz[2]-z) <= .5 for z in levels)
              else "pending" if xyz is None or None in levels else "fail")
    rows.append(finding("terminal_ceiling_host", status, [mark], host_face=host, element=device["id"],
                        insertion_mm=xyz, covering_face_levels_mm=levels))
    return rows


def service_gap(device, room, arch, elements, rule):
    mark = device["mark"]
    if rule is None:
        return finding("service_gap", "pending", [mark], reason="missing_project_service_dimension")
    minimum = rule["minimum_mm"]
    outline = footprint(device)
    if outline is None:
        return finding("service_gap", "pending", [mark], reason="missing_equipment_bounds")
    bottom = device["bounds_mm"][0][2]
    lower = elevation(room)
    if lower is None or not finite(room.get("height_mm")):
        return finding("service_gap", "pending", [mark], reason="missing_room_vertical_extent")
    surfaces = []
    for face in arch.get("ceiling_tops", []):
        shape = polygon(face)
        if shape is None or outline.intersection(shape).area <= .01:
            continue
        z = elevation(face)
        if z is None:
            return finding("service_gap", "pending", [mark], reason="nonhorizontal_ceiling")
        if lower <= z <= lower+room["height_mm"]:
            surfaces.append((z, face["id"], shape))
    from shapely.ops import unary_union
    if not surfaces or not unary_union([s[2] for s in surfaces]).buffer(.5).covers(outline):
        return finding("service_gap", "pending", [mark], reason="incomplete_ceiling_top_coverage")
    z, ceiling_id, _ = max(surfaces, key=lambda s:s[0])
    obstructions, unmeasured = [], []
    for other in elements:
        if other["id"] == device["id"]:
            continue
        hull = footprint(other)
        if hull is None:
            unmeasured.append(other["id"])
            continue
        lo, hi = other["bounds_mm"]
        if (hull.intersection(outline).area > .01 and hi[2] > bottom-minimum+.001 and lo[2] < bottom-.001):
            obstructions.append(other["id"])
    status = "fail" if bottom-z+.001 < minimum or obstructions else "pending" if unmeasured else "pass"
    return finding("service_gap", status, [mark], requirement=rule, measured_vertical_mm=bottom-z,
                   element=device["id"], ceiling_top_id=ceiling_id, ceiling_top_z_mm=z, equipment_bottom_z_mm=bottom,
                   obstructing_hvac_bounds=obstructions, missing_hvac_bounds=unmeasured,
                   scope="Vertical prism below the native housing to the linked ceiling top, including observed HVAC bounds.")
