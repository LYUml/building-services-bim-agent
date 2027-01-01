"""Build local room and equipment records. No design duties are inferred."""
from collections import Counter
import math

from bsa.owner_components import connected_components


def room_record(uid, number, name, level, area, height, geometry):
    return dict(uid=uid, number=number, name=name, level=level, area_m2=area,
                height_m=height, geometry=geometry, terminals=[])


def connected_groups(elements, edges):
    """Owner proximity through explicit port contacts. Equipment may have several circuits."""
    graph = {e["uid"]: set() for e in elements}
    if len(graph) != len(elements):
        raise ValueError("Duplicate mechanical member identity")
    for edge in edges:
        a, b = edge["owners"]
        graph[a].add(b)
        graph[b].add(a)
    groups = []
    for members in connected_components(graph):
        groups.append(dict(key=min(members), members=sorted(members),
                           contacts=sum(len(graph[m]) for m in members)//2))
    return groups


def revit_contacts(elements):
    by_id = {e["id"]: e for e in elements}
    ports = {(e["id"], p["id"]): p for e in elements for p in e["ports"]}
    edges = []
    rejected = Counter()
    for key, port in ports.items():
        for other in port["peers"]:
            peer = tuple(other)
            if peer not in ports or list(key) not in ports[peer]["peers"]:
                rejected["missing_or_one_sided"] += 1
                continue
            if key >= peer:
                continue
            gap = math.dist(port["xyz_mm"], ports[peer]["xyz_mm"])
            tap = "Curve" in (port["connector_type"], ports[peer]["connector_type"])
            if not tap and gap > 0.5:
                rejected["gap_over_0_5_mm"] += 1
                continue
            edges.append(dict(owners=[by_id[key[0]]["uid"], by_id[peer[0]]["uid"]],
                              ports=[key[1], peer[1]], origin_distance_mm=round(gap, 5),
                              contact="native_curve_tap" if tap else "coincident_ends"))
    return edges, dict(rejected)


def room_prisms(data):
    """Use the same validated boundary set for association and exception review."""
    from shapely import Polygon

    rooms, shapes, bounds, usable = [], [], [], []
    for source in data["rooms"]:
        height = source["height_mm"] / 1000
        row = room_record(source["uid"], source["number"], source["name"], source["level"],
                          source["area_m2"], height, "missing_or_ambiguous")
        rooms.append(row)
        rings = [loop for loop in source["loops_mm"] if len(loop) >= 3]
        if not rings or len(rings) != len(source["loops_mm"]) or height <= 0:
            continue
        rings.sort(key=lambda ring: Polygon(ring).area, reverse=True)
        footprint = Polygon(rings[0], rings[1:])
        floor = rings[0][0][2]
        area = footprint.area / 1e6
        if (not footprint.is_valid or area <= 0 or source["area_m2"] <= 0
                or abs(area-source["area_m2"]) > max(.02, .01*area)
                or any(abs(point[2]-floor) > 0.1 for ring in rings for point in ring)):
            continue
        row["geometry"] = "revit_boundary_and_unbounded_height"
        row["boundary_basis"] = source.get("boundary_basis")
        shapes.append(footprint)
        bounds.append((floor, floor + source["height_mm"]))
        usable.append(row)
    return rooms, shapes, bounds, usable


def revit_features(data):
    from shapely import Point, STRtree

    rooms, shapes, bounds, usable = room_prisms(data)
    tree = STRtree(shapes)
    elements = data["elements"]
    edges, issues = revit_contacts(elements)
    touching = {uid for edge in edges for uid in edge["owners"]}
    for item in elements:
        if item["category"] != "OST_DuctTerminal" or not item["point_mm"]:
            continue
        x, y, z = item["point_mm"]
        matches = [idx for idx in tree.query(Point(x, y), predicate="within")
                   if bounds[idx][0] <= z <= bounds[idx][1]]
        if len(matches) != 1:
            continue
        kinds = {port["system_type"] for port in item["ports"]}
        usable[matches[0]]["terminals"].append(dict(
            uid=item["uid"], id=item["id"], family=item["family"], type=item["type"],
            mark=item["mark"], system=next(iter(kinds)) if len(kinds) == 1 else None,
            flow_l_s=item["flow_l_s"], point_mm=item["point_mm"],
            sections_mm=[p["size_mm"] for p in item["ports"]],
            connection="reciprocal_contact" if item["uid"] in touching else "unconfirmed",
            association="insertion_inside_one_boundary_prism"))
    return assemble(rooms, elements, edges, issues, data["sheets"], "revit_hvac_contact")


def open_ifc(folder, record):
    import ifcopenshell
    filename, = record["evidence"]["files"]
    return ifcopenshell.open(str(folder / "source" / filename))


def ifc_features(path):
    import ifcopenshell
    from ifcopenshell.util.element import get_container, get_type, get_pset
    from shapely import Polygon, union_all
    from bsa import ifc_port_inventory
    from .ifc2graph import space_meshes

    inventory = ifc_port_inventory.inspect(path)
    model = ifcopenshell.open(str(path))
    projects = model.by_type("IfcProject")
    if len(projects) != 1 or not projects[0].UnitsInContext:
        raise ValueError("One IFC project with declared units required")
    units = [u for u in projects[0].UnitsInContext.Units if getattr(u, "UnitType", None) == "LENGTHUNIT"]
    if len(units) != 1:
        raise ValueError("One IFC length unit required")
    ifc_port_inventory.validate_length_unit(units[0])
    rooms = {}
    for space, level, mesh in space_meshes(model):
        if space.GlobalId in rooms:
            raise ValueError("Duplicate IFC space identity")
        area = height = None
        if mesh is not None and len(mesh[1]):
            vertices, faces = mesh
            triangles = [Polygon(t) for t in vertices[faces, :2]]
            area = round(union_all([t for t in triangles if t.area > 0]).area, 6)
            height = round(float(vertices[:, 2].max() - vertices[:, 2].min()), 6)
        rooms[space.GlobalId] = room_record(space.GlobalId, space.Name, space.LongName or space.Name,
            level, area, height, "ifc_projected_mesh_and_z_span" if area and height else "missing_or_ambiguous")
    owners = {p["guid"]: p["owner_guids"][0] for p in inventory["ports"] if len(p["owner_guids"]) == 1}
    edges = []
    for connection in inventory["connections"]:
        a, b = connection["port_guids"]
        if a in owners and b in owners and owners[a] != owners[b]:
            edges.append(dict(owners=[owners[a], owners[b]], ports=[a, b], relation=connection["guid"]))
    linked = {uid for edge in edges for uid in edge["owners"]}
    elements = []
    for item in model.by_type("IfcDistributionElement"):
        symbol = get_type(item)
        air = item.is_a() == "IfcAirTerminal" or (symbol and symbol.is_a("IfcAirTerminalType"))
        elements.append(dict(uid=item.GlobalId, category="IfcAirTerminal" if air else item.is_a(),
                             name=item.Name, type_uid=symbol.GlobalId if symbol else None))
        if not air:
            continue
        space = get_container(item, should_get_direct=True)
        if space is None or space.GlobalId not in rooms:
            continue
        classification = get_pset(item, "Mechanical", "System Classification")
        system = {"Supply Air": "SupplyAir", "Return Air": "ReturnAir",
                  "Exhaust Air": "ExhaustAir"}.get(classification)
        rooms[space.GlobalId]["terminals"].append(dict(
            uid=item.GlobalId, id=item.id(), family=item.Name, type=item.ObjectType,
            association="IfcRelContainedInSpatialStructure", system=system, flow_l_s=None,
            connection="ifc_relationship" if item.GlobalId in linked else "unconfirmed"))
    result = assemble(list(rooms.values()), elements, edges, inventory["counts"], [], "ifc_distribution_relation")
    result.update(ifc_project=projects[0].GlobalId, ifc_schema=model.schema)
    return result


def assemble(rooms, elements, edges, diagnostics, sheets, basis):
    if not rooms or len({r["uid"] for r in rooms}) != len(rooms):
        raise ValueError("Expected a unique room inventory")
    groups = connected_groups(elements, edges)
    by_member = {uid: group["key"] for group in groups for uid in group["members"]}
    for room in rooms:
        for t in room["terminals"]:
            t["group"] = by_member[t["uid"]]
    n_terminals = sum(e["category"] in ("OST_DuctTerminal", "IfcAirTerminal") for e in elements)
    associated = sum(len(r["terminals"]) for r in rooms)
    counts = dict(rooms=len(rooms), usable_rooms=sum(r["geometry"] != "missing_or_ambiguous" for r in rooms),
                  members=len(elements), terminals=n_terminals, associated=associated, unassigned=n_terminals-associated,
                  port_pairs=len(edges), groups=len(groups), sheets=len(sheets))
    return dict(rooms=rooms, counts=counts, sheets=sheets, network=dict(
        basis=basis, elements=elements, edges=edges, groups=groups, diagnostics=diagnostics))
