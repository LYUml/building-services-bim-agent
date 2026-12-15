"""Bind project coordination rooms to measured sections without fabricating IFC spaces."""

from collections import Counter
import math

import shapely as sh

from . import ifc_voids


def resolve(data, selected):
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
        if not isinstance(record, dict) or set(record) != {"cell", "use", "basis"}:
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
    evidence, rooms = {}, {}
    for key, record in selected.items():
        ref = record["cell"]
        floor, section, cell = cells[ref]
        rooms[key] = profile(data, floor, section, cell)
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
    return rooms, evidence, sorted(cells.keys() - ids)


def check_openings(data, section, cell, room):
    # Use the same frontage checks as declared spaces, with the cell ID as a
    # local dictionary key only. No new IFC entity or source GUID is issued.
    key = cell["id"]
    voids = data.get("void_review", {})
    for guid, v in voids.items():
        if v.get("status") == "hold" and v.get("host") in cell["walls"]:
            raise ValueError("Confirm wall opening " + guid + " at " + key)
    scope = {key: dict(wall_boundaries=[dict(wall=w) for w in cell["walls"]])}
    rows = [*data["elements"], dict(room, category="area", guid=key)]
    ifc_voids.flag_rooms(voids, rows, scope)
    ifc_voids.check_rooms(dict(void_review=voids, rooms=scope), [key])
    pending = {r["guid"] for r in section["pending"]}
    for item in data["elements"]:
        if (
            item["floor"] == room["floor"]
            and item["guid"] in pending
            and room["p"].distance(sh.from_wkt(item["wkt"])) <= ifc_voids.TOL
        ):
            raise ValueError("Review unresolved wall or opening at " + key)


def profile(data, floor, section, cell):
    ref = cell["id"]
    info = cell.get("vertical", {})
    if (
        not cell["doors"]
        or not cell["walls"]
        or cell["holes"]
        or info.get("status") != "bounded"
    ):
        raise ValueError(
            "Need door contact, a simple outline, floor and soffit at " + ref
        )
    z = info["floor"]["z_m"]
    high = info["soffit"]["z_m"]
    p = sh.from_wkt(cell["wkt"])
    if (
        not z < section["cut_m"] < high
        or not math.isclose(high - z, info["height_m"], rel_tol=0, abs_tol=1e-6)
        or not all(
            info[plane]["complete"] and info[plane]["sources"]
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
    check_openings(data, section, cell, room)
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
                profile(data, floor, section, cell)
            except ValueError as exc:
                cell["coordination"] = dict(status="review", reason=str(exc))
            else:
                cell["coordination"] = dict(
                    status="needs_use",
                    reason="Supply project use and basis for air coordination",
                )
                candidates += 1
    return candidates
