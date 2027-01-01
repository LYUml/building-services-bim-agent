"""Bounded reuse of two horizontal supply footprints. Never transfer design duties."""
from collections import defaultdict
from pathlib import Path

from bsa.module_contract import read_json
from .case_features import open_ifc


def ifc_reader(folder, case):
    import ifcopenshell.geom as geom
    from ifcopenshell.util.element import get_pset
    from ifcopenshell.util.shape import get_vertices
    from shapely import Polygon, union_all

    model = open_ifc(folder, case)
    settings = geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    edges = defaultdict(list)
    network = read_json(folder / "network.json")
    for edge in network["edges"]:
        for uid in edge["owners"]:
            edges[uid].append(edge)

    def mesh(product):
        shape = geom.create_shape(settings, product)
        return get_vertices(shape.geometry).copy(), shape.geometry.faces

    def read(room, terminals):
        space = model.by_guid(room["uid"])
        verts, faces = mesh(space)
        triangles = [Polygon(verts[list(faces[i:i+3]), :2]) for i in range(0, len(faces), 3)]
        footprint = union_all([p for p in triangles if p.area])
        z = (verts[:, 2].min(), verts[:, 2].max())
        observations = []
        for term in terminals:
            uid = term["uid"]
            item = model.by_guid(uid)
            if (len(item.ContainedInStructure) != 1 or item.ContainedInStructure[0].RelatingStructure != space
                    or get_pset(item, "Mechanical", "System Classification") != "Supply Air"
                    or len(edges[uid]) != 1):
                raise ValueError("missing_unique_space_supply_or_port")
            edge = edges[uid][0]
            rel = model.by_guid(edge["relation"])
            if (not rel.is_a("IfcRelConnectsPorts") or
                    {rel.RelatingPort.GlobalId, rel.RelatedPort.GlobalId} != set(edge["ports"])):
                raise ValueError("missing_original_port_relation")
            vertices, _ = mesh(item)
            observations.append((vertices.min(axis=0), vertices.max(axis=0), edge["relation"]))
        return footprint, z, observations

    return read


def native_reader(folder):
    from shapely import Polygon

    native = read_json(folder / "native.json")
    rooms = {r["uid"]: r for r in native["rooms"]}
    devices = {e["uid"]: e for e in native["elements"]}

    def read(room, terminals):
        source = rooms[room["uid"]]
        rings = sorted(source["loops_mm"], key=lambda r: Polygon(r).area, reverse=True)
        footprint = Polygon(rings[0], rings[1:])
        z = rings[0][0][2]
        observations = []
        for t in terminals:
            device = devices[t["uid"]]
            if not device.get("host_face") or not device.get("bounds_mm"):
                raise ValueError("missing_hosted_bounds")
            lo, hi = device["bounds_mm"]
            observations.append((lo, hi, device["host_face"]))
        return footprint, (z, z+source["height_mm"]), observations

    return read


def check(room, terminals, read, grade):
    """Accept only two distinct, horizontal, non-overlapping bodies inside the space."""
    from shapely import box

    area, z, devices = read(room, terminals)
    scale = 1000 if grade == "ifc_geometry" else 1
    if (area.geom_type != "Polygon" or not area.is_valid or area.is_empty or area.interiors
            or abs(area.area * scale**2 / 1e6 - room["area_m2"]) > .02):
        raise ValueError("room_projection")
    x0, y0, x1, y1 = area.bounds
    rows, shapes = [], []
    for term, (lo, hi, relation) in zip(terminals, devices, strict=True):
        body = box(*lo[:2], *hi[:2])
        depth = hi[2]-lo[2]
        if not 0 < depth < min(hi[0]-lo[0], hi[1]-lo[1]):
            raise ValueError("not_horizontal")
        if not area.covers(body) or not z[0] <= lo[2] < hi[2] <= z[1]:
            raise ValueError("outside_space")
        if any(body.intersects(p) for p in shapes):
            raise ValueError("overlapping_devices")
        shapes.append(body)
        centre = [(a+b)/2 for a, b in zip(lo, hi)]
        rows.append(dict(uid=term["uid"], id=term["id"], evidence=relation,
                         centre_mm=[round(float(v)*scale, 4) for v in centre],
                         uv=[round(float((centre[0]-x0)/(x1-x0)), 8), round(float((centre[1]-y0)/(y1-y0)), 8)]))
    if abs(rows[0]["centre_mm"][2]-rows[1]["centre_mm"][2]) > .5:
        raise ValueError("different_elevations")
    return dict(status="pass", grade=grade, supply_pair=sorted(rows, key=lambda x: (x["uv"], x["uid"])),
                room_bounds_mm=[round(v*scale, 4) for v in area.bounds],
                transfer="relative XY only", transferable_duties=False)


def evaluate(folder, case, rooms):
    """Return a fresh decision per source room. IFC evidence is limited to geometry."""
    result = {}
    reader = None
    for room in rooms:
        uid = room["uid"]
        terminals = [t for t in room["terminals"] if t["system"] == "SupplyAir"]
        if len(terminals) != 2 or any(t["system"] is None for t in room["terminals"]):
            result[uid] = dict(status="pending", reason="supply_pair_not_established")
            continue
        if case.get("ifc_project"):
            grade = "ifc_geometry"
            if reader is None:
                reader = ifc_reader(Path(folder), case)
        elif room.get("review", {}).get("status") == "pass":
            grade = "reviewed_native"
            if reader is None:
                reader = native_reader(Path(folder))
        else:
            result[uid] = dict(status="pending", reason="native_review_required")
            continue
        try:
            result[uid] = check(room, terminals, reader, grade)
        except RuntimeError:
            result[uid] = dict(status="pending", reason="unreadable_geometry")
        except ValueError as exc:
            result[uid] = dict(status="fail", reason=str(exc))
    return result
