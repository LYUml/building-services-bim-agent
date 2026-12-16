"""Reserve unfilled wall voids for coordination, without inferring a fill or airflow."""

import numpy as np
import shapely as sh
from shapely import affinity

from bsa.field import spaces
from . import ifc_enclosures, ifc_section

# Metres. This is a geometric witness for a keep-out, never a fabrication tolerance.
TOL = 0.001


def planes(mesh, host):
    """Sample the widest common height bands away from end caps and ledges."""
    low = np.maximum(mesh.bounds[0], host.bounds[0])
    high = np.minimum(mesh.bounds[1], host.bounds[1])
    if high[2] - low[2] <= TOL:
        raise ValueError("No shared height with the identified wall")
    if np.min((high - low)[:2]) <= 0.0001:
        raise ValueError("No plan overlap with the identified wall")
    levels = sorted(
        {
            float(z)
            for slab in (mesh, host)
            for z in slab.vertices[:, 2]
            if low[2] <= z <= high[2]
        }
    )
    bands = sorted(zip(levels, levels[1:]), key=lambda p: p[0] - p[1])
    return [(a + b) / 2 for a, b in bands[:8] if b - a > TOL]


def witness(mesh, host, rep):
    """A Body must meet material. A Reference describes an existing cut."""
    if rep not in ("Body", "Reference"):
        raise ValueError("Unknown wall void representation")
    reason = "No stable common section"
    for z in planes(mesh, host):
        try:
            hole = ifc_section.section(mesh, z)
            wall = ifc_section.section(host, z)
            overlap = hole.intersection(wall).area
            if rep == "Body":
                if overlap <= 1e-5:
                    reason = "No wall material at the opening section"
                    continue
                return dict(plane_m=z, overlap_m2=overlap)
            core = hole.buffer(-TOL)
            if core.is_empty or core.intersects(wall):
                reason = "Reference opening conflicts with wall material"
                continue
            jambs, _ = ifc_enclosures.frontages(hole)
            gaps = [p.distance(wall) for p in jambs]
            if max(gaps) > TOL:
                reason = "Reference opening jambs do not meet their wall"
                continue
            return dict(plane_m=z, overlap_m2=overlap, jamb_gaps_m=gaps)
        except ValueError as exc:
            reason = str(exc)
    raise ValueError(reason)


def contiguous_prisms(mesh):
    """Some exporters split a single opening at the plane of the wall."""
    low, high = mesh.bounds[:, 2]
    parts = mesh.split(only_watertight=False, repair=False)
    profiles = []
    for part in parts:
        if not part.is_volume:
            return False
        z = part.vertices[:, 2]
        normals = np.abs(part.face_normals[:, 2])
        if not (
            np.all((np.abs(z - low) <= 1e-6) | (np.abs(z - high) <= 1e-6))
            and np.all((normals < 1e-8) | (normals > 1 - 1e-8))
        ):
            return False
        profiles.append(ifc_section.section(part, (low + high) / 2))
    joined = sh.union_all(profiles, grid_size=1e-6)
    return (
        isinstance(joined, sh.Polygon)
        and not joined.interiors
        and abs(joined.area - sum(p.area for p in profiles)) <= 1e-6
    )


def envelope(mesh, rotation):
    """Bound the entire swept feature including any offset head."""
    if not mesh.is_watertight or (mesh.body_count != 1 and not contiguous_prisms(mesh)):
        raise ValueError("Need one closed opening or contiguous upright prisms")
    xy = sh.MultiPoint(mesh.vertices[:, :2])
    p = ifc_section.box_polygon([xy])
    low, high = map(float, mesh.bounds[:, 2])
    if high - low <= TOL or p.area < 1e-5:
        raise ValueError("Degenerate wall void")
    return dict(
        wkt=affinity.rotate(p, rotation, origin=(0, 0)).wkt, z=low, h=high - low
    )


def host_review(record, mesh, walls, meshes, settings, model):
    """Record positive section witnesses only. Never infer a new void relationship."""
    host = record["host"]
    z0, z1 = map(float, mesh.bounds[:, 2])
    low, high = map(float, meshes[host].bounds[:, 2])
    box = sh.from_wkt(record["wkt"])
    hits = []
    for guid, row in sorted(walls.items()):
        if guid == host or min(z1, row["z"] + row["h"]) - max(z0, row["z"]) <= TOL:
            continue
        # Mid-height extents are a shortlist, never proof that another wall is clear.
        if box.distance(sh.from_wkt(row["wkt"])) > TOL:
            continue
        try:
            if guid not in meshes:
                meshes[guid] = ifc_section.geometry(settings, model.by_guid(guid))
            event = witness(mesh, meshes[guid], "Body")
        except (RuntimeError, ValueError, sh.errors.GEOSException):
            continue
        hits.append(dict(wall=guid, floor=row["floor"], **event))
    return dict(
        declared_range_m=[low, high],
        body_range_m=[z0, z1],
        gap_m=max(0.0, z0 - high, low - z1),
        section_contacts=hits,
    )


def held_bodies(data):
    """All placed, closed Body envelopes with unresolved hosts, across storeys."""
    for guid, record in data.get("void_review", {}).items():
        if (
            record["status"] == "hold"
            and record.get("representation") == "Body"
            and {"wkt", "z", "h"} <= record.keys()
        ):
            yield dict(
                id="unresolved opening " + guid,
                category="separator",
                kind="WALL_VOID",
                p=sh.from_wkt(record["wkt"]),
                z=record["z"],
                h=record["h"],
            )


def reserve(model, settings, rows, seen, rotation, reject):
    """Keep failed observations with their source identity for project review."""
    walls = {r["guid"]: r for r in rows if r["kind"] == "WALL"}
    observations = {}
    meshes = {}
    for opening in model.by_type("IfcOpeningElement"):
        links = opening.VoidsElements
        if opening.HasFillings or not any(
            link.RelatingBuildingElement.is_a("IfcWall") for link in links
        ):
            continue
        guid = opening.GlobalId
        if not guid or guid in seen:
            raise ValueError("Missing or duplicate IFC GUID")
        seen.add(guid)
        record = observations[guid] = dict(
            step=opening.id(), status="hold", construction_approved=False
        )
        try:
            if len(links) != 1:
                raise ValueError("Ambiguous opening host")
            link = links[0]
            wall = link.RelatingBuildingElement
            host = wall.GlobalId
            record.update(host=host, relationship=link.GlobalId, host_step=wall.id())
            reps = (
                opening.Representation.Representations if opening.Representation else ()
            )
            reps = [
                r for r in reps if r.RepresentationIdentifier in ("Body", "Reference")
            ]
            if len(reps) != 1:
                raise ValueError("Need a single Body or Reference for the wall void")
            rep = reps[0].RepresentationIdentifier
            record.update(representation=rep, representation_step=reps[0].id())
            mesh = ifc_section.geometry(settings, opening, representation=reps[0])
            bounds = envelope(mesh, rotation)
            record.update(bounds)
            if host not in walls:
                raise ValueError("No verified section for the identified wall")
            floor = walls[host]["floor"]
            record.update(floor=floor)
            if host not in meshes:
                meshes[host] = ifc_section.geometry(settings, wall)
            try:
                record.update(witness(mesh, meshes[host], rep))
            except (ValueError, sh.errors.GEOSException):
                if rep == "Body":
                    record["host_review"] = host_review(
                        record, mesh, walls, meshes, settings, model
                    )
                raise
        except (RuntimeError, ValueError, sh.errors.GEOSException) as exc:
            record.update(reason=str(exc))
            reject(opening, str(exc))
            continue
        tag = "v" + str(opening.id())
        record.update(status="exclude", id=tag)
        rows.append(
            dict(
                id=tag,
                floor=floor,
                unit="",
                usage="UNASSIGNED",
                category="separator",
                kind="WALL_VOID",
                guid=guid,
                geometry_guid=guid,
                host=host,
                section="exclusion",
                **bounds,
            )
        )
    return observations


def at_frontage(room, wall, opening):
    """Only exclude distant parts of a straight wall with known room contact."""
    if wall is None or wall.minimum_rotated_rectangle.area - wall.area > 1e-6:
        return True
    length, depth, dx, dy = spaces.frame(wall)
    if length <= depth + TOL:
        return True
    contact = sh.intersection(room.boundary, wall, grid_size=1e-6)
    if contact.length <= TOL:
        return True
    along = (dx, dy)
    run = sh.get_coordinates(contact) @ along
    span = sh.get_coordinates(opening) @ along
    return max(run.min(), span.min()) <= min(run.max(), span.max()) + TOL


def flag_rooms(observations, rows, rooms):
    """Record room exposure to an unknown opening after wall recovery."""
    verified = {key: v for key, v in observations.items() if v["status"] == "exclude"}
    if not verified:
        return
    shapes = {key: sh.from_wkt(v["wkt"]) for key, v in verified.items()}
    hosts = {v["host"] for v in verified.values()}
    profiles = {r["guid"]: sh.from_wkt(r["wkt"]) for r in rows if r["guid"] in hosts}
    for r in rows:
        if r["category"] != "area":
            continue
        room = rooms[r["guid"]]
        walls = {ref["wall"] for ref in room["wall_boundaries"]}
        p = sh.from_wkt(r["wkt"])
        affected = []
        for key, v in verified.items():
            if min(r["z"] + r["h"], v["z"] + v["h"]) <= max(r["z"], v["z"]):
                continue
            if p.distance(shapes[key]) <= TOL or (
                v["host"] in walls
                and at_frontage(p, profiles.get(v["host"]), shapes[key])
            ):
                affected.append(key)
        if affected:
            room["unfilled_voids"] = sorted(affected)


def affected(data, scope):
    return {
        key: data["rooms"][key]["unfilled_voids"]
        for key in sorted(set(scope) & data["rooms"].keys())
        if data["rooms"][key].get("unfilled_voids")
    }


def check_rooms(data, scope):
    if not data.get("void_review"):
        return
    holds = affected(data, scope)
    if holds:
        guid, voids = next(iter(holds.items()))
        raise ValueError("Confirm unfilled wall void " + voids[0] + " at room " + guid)
