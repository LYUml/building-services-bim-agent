"""Bind project coordination rooms to measured sections without fabricating IFC spaces."""

from collections import Counter
import math

import shapely as sh

from . import ifc_voids


def resolve(data, selected, *, clearance_m=0):
    if data["rooms"] or any(e["category"] == "area" for e in data["elements"]):
        raise ValueError("Use the actual IFC room identities where supplied")
    if any(row.get("kind") == "IfcSpace" for row in data["pending"]):
        raise ValueError("Inspect omitted IFC spaces before using a section")
    cells = {}
    for k, section in data.get("enclosure_review", {}).items():
        for c in section["cells"]:
            if c["id"] in cells:
                raise ValueError("Ambiguous section identity")
            cells[c["id"]] = (k, section, c)
    for record in selected.values():
        if (
            not isinstance(record, dict)
            or set(record) - {"soffit"} != {"cell", "use", "basis"}
            or ("soffit" in record and record["soffit"] != "reserve_edge")
        ):
            raise ValueError("Expected cell, use and basis for each section")
        if (
            not isinstance(record["cell"], str)
            or record["cell"] not in cells
            or not isinstance(record["basis"], str)
            or not record["basis"].strip()
        ):
            raise ValueError(
                "Identify a surveyed cell and record the basis for its use"
            )
    ids = {r["cell"] for r in selected.values()}
    if len(ids) != len(selected):
        raise ValueError("Duplicate selected cell")
    from . import ifc_passages

    links = ifc_passages.jointly_reserved(data, ids)
    evidence, rooms = {}, {}
    for key, record in selected.items():
        ref = record["cell"]
        floor, section, cell = cells[ref]
        reserved = links.get(ref, {})
        rooms[key] = profile(
            data,
            floor,
            section,
            cell,
            reserved=reserved,
            edge_clearance=clearance_m if "soffit" in record else None,
        )
        evidence[key] = dict(
            cell=ref,
            storey=floor,
            cut_m=section["cut_m"],
            walls=cell["walls"],
            doors=cell["doors"],
            windows=cell["windows"],
            vertical=cell["vertical"],
            use=record["use"],
            basis=record["basis"],
        )
        if reserved:
            evidence[key]["reserved_voids"] = sorted(reserved)
        if clear := rooms[key].pop("separated_openings", None):
            evidence[key]["separated_openings"] = clear
        if edge := rooms[key].get("soffit_edge"):
            evidence[key]["soffit_edge"] = edge
        if reserve := rooms[key].get("ceiling_reserve"):
            evidence[key]["ceiling_reserve"] = reserve
    return rooms, evidence, sorted(cells.keys() - ids)


def separated(v, room, host):
    """Prove a vertical gap to both this room and the entire declared wall."""
    proof = v.get("host_review")
    if (
        v.get("representation") != "Body"
        or not host
        or host["floor"] != v.get("floor")
        or not proof
        or not {"body_range_m", "declared_range_m", "gap_m"} <= proof.keys()
        or not {"z", "h", "wkt"} <= v.keys()
    ):
        return None
    start, end = proof["body_range_m"]
    low, high = proof["declared_range_m"]
    if not (
        all(math.isfinite(n) for n in (low, high, start, end))
        and high > low
        and end > start
        and math.isclose(low, host["z"], rel_tol=0, abs_tol=1e-6)
        and math.isclose(high - low, host["h"], rel_tol=0, abs_tol=1e-6)
        and math.isclose(start, v["z"], rel_tol=0, abs_tol=1e-6)
        and math.isclose(end - start, v["h"], rel_tol=0, abs_tol=1e-6)
        and math.isclose(
            max(0.0, start - high, low - end), proof["gap_m"], rel_tol=0, abs_tol=1e-6
        )
        and max(start - high, low - end) > ifc_voids.TOL + 1e-9
    ):
        return None
    gap = max(start - room["z"] - room["h"], room["z"] - end)
    if gap > ifc_voids.TOL + 1e-9:
        return dict(wall=v["host"], wall_gap_m=proof["gap_m"], room_gap_m=gap)
    return None


def held_contacts(data, cell, room, section):
    """Keep disputed placements under review at their actual elevation too."""
    clear = {}
    for guid, v in data.get("void_review", {}).items():
        if v["status"] != "hold":
            continue
        declared = v.get("host") in cell["walls"]
        if declared:
            walls = [
                r
                for r in data["elements"]
                if r["guid"] == v["host"] and r["kind"] == "WALL"
            ]
            gap = separated(v, room, walls[0] if len(walls) == 1 else None)
            if gap is not None:
                clear[guid] = gap
                continue
            raise ValueError("Confirm wall opening " + guid + " at " + cell["id"])
        if v.get("representation") != "Body" or not {"z", "h", "wkt"} <= v.keys():
            continue
        if (
            min(room["z"] + room["h"], v["z"] + v["h"])
            < max(room["z"], v["z"]) - ifc_voids.TOL
        ):
            continue
        hits = v.get("host_review", {}).get("section_contacts", [])
        opening = sh.from_wkt(v["wkt"])
        touches = room["p"].distance(opening) <= ifc_voids.TOL
        for hit in hits:
            if hit["wall"] not in cell["walls"]:
                continue
            faces = [
                row for row in section.get("walls", []) if row["guid"] == hit["wall"]
            ]
            wall = sh.from_wkt(faces[0]["wkt"]) if len(faces) == 1 else None
            if ifc_voids.at_frontage(room["p"], wall, opening):
                touches = True
        if touches:
            raise ValueError("Check misplaced opening " + guid + " at " + cell["id"])
    return clear


def check_openings(data, section, cell, room, reserved=()):
    # Use the same frontage checks as declared spaces, with the cell ID as a
    # local dictionary key only. No new IFC entity or source GUID is issued.
    key = cell["id"]
    voids = data.get("void_review", {})
    if clear := held_contacts(data, cell, room, section):
        room["separated_openings"] = clear
    scope = {key: dict(wall_boundaries=[dict(wall=w) for w in cell["walls"]])}
    rows = [*data["elements"], dict(room, category="area", guid=key)]
    ifc_voids.flag_rooms(voids, rows, scope)
    if reserved:
        if set(scope[key].get("unfilled_voids", [])) != set(reserved):
            raise ValueError("Unaccounted wall opening at " + key)
    else:
        ifc_voids.check_rooms(dict(void_review=voids, rooms=scope), [key])
    pending = {r["guid"] for r in section["pending"]}
    for item in data["elements"]:
        if (
            item["floor"] == room["floor"]
            and item["guid"] in pending
            and room["p"].distance(sh.from_wkt(item["wkt"])) <= ifc_voids.TOL
        ):
            raise ValueError("Review unresolved wall or opening at " + key)


def ceiling_exclusion(data, info, cut, ref):
    """Keep the entire interval from the survey sheet up to the structural face."""
    plane = info.get("ceiling_limit", {})
    z = plane.get("z_m", float("nan"))
    faces = data["vertical_review"].get("ceiling_surfaces", [])
    surfaces = {v["guid"]: v for v in faces}
    refs = sorted(v["guid"] for v in plane.get("sources", []))
    depth = info["soffit"]["z_m"] - z
    if not (
        info["status"] == "limited"
        and plane.get("complete")
        and plane["uncovered_m2"] == 0
        and depth >= 0.003
        and z > cut
        and refs
        and len(set(refs)) == len(refs)
        and len(surfaces) == len(faces)
        and all(g in surfaces and abs(surfaces[g]["z_m"] - z) <= 1e-6 for g in refs)
        and not info["reasons"]
        and not info.get("possible_intrusions")
        and all(r["low_m"] >= z for r in info["overhead_bodies"])
        and abs(info["below_ceiling_m"] + depth - info["height_m"]) <= 1e-6
    ):
        raise ValueError("Check ceiling surface evidence at " + ref)
    return dict(
        soffit_m=info["soffit"]["z_m"],
        depth_m=depth,
        basis="survey",
        source="IFC ceiling surface "
        + ", ".join(refs)
        + ". Confirm thickness, supports and service clearance.",
    )


def profile(data, floor, section, cell, *, reserved=(), edge_clearance=None):
    ref = cell["id"]
    info = cell.get("vertical", {})
    if (
        not cell["doors"]
        or not cell["walls"]
        or cell["holes"]
        or not info.get("floor")
        or not info.get("soffit")
        or (info.get("status") not in ("bounded", "limited") and edge_clearance is None)
    ):
        raise ValueError(
            "Need door contact, a simple outline, floor and soffit at " + ref
        )
    z = info["floor"]["z_m"]
    high = info["soffit"]["z_m"]
    p = sh.from_wkt(cell["wkt"])
    edge = None
    if edge_clearance is not None:
        from . import ifc_soffit

        edge = ifc_soffit.reserve(data, info, section, p, edge_clearance)
    if (
        not z < section["cut_m"] < high
        or not math.isclose(
            high - z,
            edge["height_m"] if edge else info["height_m"],
            rel_tol=0,
            abs_tol=1e-6,
        )
        or not all(
            (info[plane]["complete"] or (edge and plane == "soffit"))
            and info[plane]["sources"]
            for plane in ("floor", "soffit")
        )
        or not p.is_valid
        or p.geom_type != "Polygon"
        or p.interiors
        or p.is_empty
    ):
        raise ValueError("Inconsistent section or height evidence for " + ref)
    links = [
        r
        for r in section["openings"]
        if ref in r["adjacent"] and r["kind"] == "DOOR" and len(set(r["adjacent"])) == 2
    ]
    if Counter(r["guid"] for r in links) != Counter(cell["doors"]):
        raise ValueError("Unresolved door evidence at " + ref)
    room = dict(id=ref, floor=floor, wkt=cell["wkt"], z=z, h=high - z, p=p)
    if edge:
        room["soffit_edge"] = edge
    if info["status"] == "limited" or "ceiling_limit" in info:
        room["ceiling_reserve"] = ceiling_exclusion(data, info, section["cut_m"], ref)
    check_openings(data, section, cell, room, reserved)
    return room


def screen(data):
    """Expose the same geometry conditions in survey and authoring."""
    candidates = 0
    missing = any(r.get("kind") == "IfcSpace" for r in data["pending"])
    for floor, section in data["enclosure_review"].items():
        for cell in section["cells"]:
            try:
                if missing:
                    raise ValueError("Inspect omitted IFC spaces")
                room = profile(data, floor, section, cell)
            except ValueError as exc:
                cell["coordination"] = dict(status="review", reason=str(exc))
                if (
                    not missing
                    and "soffit_edge" in cell.get("vertical", {})
                    and not data["vertical_review"]["pending"]
                ):
                    cell["coordination"]["review_option"] = (
                        "Check straight perimeter gap against project clearance. "
                        "For air coordination only, use soffit=reserve_edge to keep the strip and clearance free."
                    )
            else:
                cell["coordination"] = dict(
                    status="needs_use",
                    reason="Supply project use and basis for air coordination",
                )
                if "separated_openings" in room:
                    cell["coordination"]["separated_openings"] = room[
                        "separated_openings"
                    ]
                if "ceiling_reserve" in room:
                    cell["coordination"]["ceiling_reserve"] = room["ceiling_reserve"]
                candidates += 1
    if data.get("paired_openings") and not missing:
        from .ifc_passages import jointly_reserved

        # A chain of openings can require more than two cells. Rehearse
        # the whole component before advertising joint eligibility.
        for floor, section in data["enclosure_review"].items():
            cells = {c["id"]: c for c in section["cells"]}
            linked = jointly_reserved(data, set(cells))
            remaining = set(linked)
            while remaining:
                group, queue = set(), [min(remaining)]
                while queue:
                    key = queue.pop()
                    if key in group:
                        continue
                    group.add(key)
                    for pair in linked[key].values():
                        queue.extend(pair["cells"])
                remaining.difference_update(group)
                try:
                    for key in sorted(group):
                        profile(data, floor, section, cells[key], reserved=linked[key])
                except ValueError:
                    continue
                for key in group:
                    cells[key]["coordination"] = dict(
                        status="needs_group",
                        select_together=sorted(group),
                        reason="Provide a use and balanced terminals for every listed cell. Keep paired openings clear.",
                    )
    return candidates
