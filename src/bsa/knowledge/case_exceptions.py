"""Reconcile the unassigned terminal census against measured room prisms or IFC owners."""

from bsa.module_contract import read_json
from .case_features import open_ifc, room_prisms


def native_exceptions(data, missing):
    from shapely import Point, STRtree

    rooms, shapes, bounds, usable = room_prisms(data)
    tree = STRtree(shapes)
    for item in data["elements"]:
        if item["uid"] not in missing:
            continue
        row = dict(uid=item["uid"], id=item["id"], mark=item.get("mark"), point_mm=item.get("point_mm"))
        if not row["point_mm"]:
            yield dict(row, reason="no_insertion_point")
            continue
        x, y, z = row["point_mm"]
        point = Point(x, y)
        xy = sorted(tree.query(point, predicate="within"))
        covered = sorted(tree.query(point, predicate="covered_by"))
        hits = [i for i in xy if bounds[i][0] <= z <= bounds[i][1]]
        walls = [i for i in covered if bounds[i][0] <= z <= bounds[i][1] and i not in hits]
        if len(hits) == 1:
            raise ValueError("Index omitted a unique room association. Rebuild this case.")
        if hits:
            reason = "overlapping_prisms"
        elif walls:
            reason = "on_boundary"
        elif xy:
            reason = "outside_height"
        else:
            reason = "outside_footprints" if len(rooms) == len(usable) else "incomplete_boundaries"
        candidates = [dict(room_uid=usable[i]["uid"], number=usable[i]["number"],
                           z_min_mm=bounds[i][0], z_max_mm=bounds[i][1],
                           vertical_gap_mm=round(max(0, bounds[i][0]-z, z-bounds[i][1]), 6),
                           inside_xy=i in xy) for i in covered]
        yield dict(row, reason=reason, candidates=candidates)


def exceptions(folder, record):
    if not record["counts"]["unassigned"]:
        return []
    network = read_json(folder / "network.json")
    assigned = {t["uid"] for room in record["rooms"] for t in room["terminals"]}
    missing = {e["uid"] for e in network["elements"] if e["category"] in ("OST_DuctTerminal", "IfcAirTerminal")
               and e["uid"] not in assigned}
    if record.get("ifc_project"):
        model = open_ifc(folder, record)
        rows = []
        for uid in sorted(missing):
            item = model.by_guid(uid)
            owners = [rel.RelatingStructure for rel in item.ContainedInStructure]
            rows.append(dict(uid=uid, id=item.id(), reason="no_direct_ifc_space",
                             containers=[dict(uid=s.GlobalId, category=s.is_a(), name=s.Name) for s in owners]))
    else:
        rows = list(native_exceptions(read_json(folder / "native.json"), missing))
    if len(rows) != record["counts"]["unassigned"] or {r["uid"] for r in rows} != missing:
        raise ValueError("Unassigned terminal census differs from verified case")
    return sorted(rows, key=lambda r: r["uid"])
