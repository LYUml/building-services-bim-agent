"""Review unverified perimeter strips against services in the reopened model."""

import math
import shapely as sh

from .interference import SectionConflict


def embed(plan, rows):
    targets = {}
    for key, evidence in plan.get("room_cells", {}).items():
        if "soffit_edge" not in evidence:
            continue
        edge = dict(evidence["soffit_edge"])
        level = plan["storeys"].index(evidence["storey"])
        mark = "SE-" + key
        keep = sh.from_wkt(edge["wkt"])
        base, top = edge["z_m"], edge["soffit_m"]
        for tag, p, low, high in rows:
            if min(high, top) > max(low, base) and keep.intersection(p).area > 1e-9:
                raise SectionConflict(
                    "Air service at unverified soffit " + key + " / " + tag, tag
                )
        plan["levels"][level]["objects"][mark] = [
            dict(
                z=base,
                h=edge["height_m"],
                rings=[list(map(list, keep.exterior.coords))],
            )
        ]
        edge.update(mark=f"AT Floor {level + 1} {mark}", level=level + 1)
        targets[key] = edge
        plan["source_pending"].append(
            dict(
                room=key,
                cell=evidence["cell"],
                gap_m2=edge["gap_m2"],
                reason="Unverified slab edge. Keep services and access clear. Check structure and thermal continuity separately.",
            )
        )
    if targets:
        plan["soffit_edges"] = targets


def check_solid(zone, rec, label):
    p = sh.from_wkt(zone["wkt"])
    h = zone["height_m"]
    if (
        rec.get("name") != zone["mark"]
        or rec["mark"] != zone["mark"]
        or rec.get("unavailable")
        or not math.isclose(
            rec.get("volume_m3", 0), h * p.area, rel_tol=1e-6, abs_tol=1e-8
        )
    ):
        raise ValueError("Incorrect " + label + " volume")
    for end, z in (("lower", zone["z_m"]), ("upper", zone["z_m"] + h)):
        points = rec.get(end) or []
        if len(points) < 3 or any(not abs(v[2] - z) < 1e-5 for v in points):
            raise ValueError("Misplaced " + label + " height")
        face = sh.Polygon([v[:2] for v in points])
        if not face.is_valid or not face.boundary.hausdorff_distance(p.boundary) < 1e-5:
            raise ValueError("Misplaced " + label + " footprint")
    return p


def service_extents(items, bays, services=None):
    from .routed_sleeves import section

    services = services or {}
    for tag, row in items.items():
        if row["native_class"] == "FamilyInstance":
            pts = row["service_body"]["vertices_m"]
            if not pts:
                raise ValueError("Missing reopened body " + tag)
            footprint = sh.MultiPoint([v[:2] for v in pts]).convex_hull
            if tag in services.get("equipment", {}):
                footprint = footprint.buffer(
                    services["equipment"][tag]["access_m"], join_style="mitre"
                )
            z = [v[2] for v in pts]
            yield tag, footprint, min(z), max(z)
        else:
            a, b = row["axis_m"]
            r = row["diameter_mm"] / 2000
            if tag in services.get("pipes", {}):
                r = max(r, section(services["pipes"][tag]) / 2000)
            axis = sh.LineString([a[:2], b[:2]])
            yield (
                tag,
                axis.buffer(r, cap_style="flat")
                if axis.length > 1e-6
                else sh.Point(a[:2]).buffer(r),
                min(a[2], b[2]) - r,
                max(a[2], b[2]) + r,
            )
    for bay in bays:
        yield (
            bay["mark"],
            sh.Polygon([p[:2] for p in bay["lower"]]),
            bay["lower"][0][2],
            bay["upper"][0][2],
        )


def verify(plan, capture, items):
    targets = plan.get("soffit_edges", {})
    observed = capture.get("soffit_edges", [])
    by_mark = {v["mark"]: v for v in observed}
    if len(observed) != len(targets) or set(by_mark) != {
        v["mark"] for v in targets.values()
    }:
        raise ValueError("Missing or repeated soffit edge")
    parts = list(
        service_extents(items, capture.get("access_zones", []), plan.get("services"))
    )
    checks = {}
    for key, edge in targets.items():
        record = by_mark[edge["mark"]]
        keep = check_solid(edge, record, "soffit edge " + key)
        strip = sh.from_wkt(edge["strip_wkt"])
        distances = {}
        for name, shape, low, high in parts:
            if min(high, edge["soffit_m"]) <= max(low, edge["z_m"]):
                continue
            gap = shape.distance(strip)
            if gap < edge["clearance_m"] - 1e-5 or keep.intersection(shape).area > 1e-7:
                raise ValueError(
                    "Reopened service in soffit setback " + key + " / " + name
                )
            distances[name] = gap
        if not distances:
            raise ValueError("Unserved partial soffit " + key)
        tag = min(distances, key=lambda t: (distances[t], t))
        checks[key] = dict(
            id=record["id"],
            mark=edge["mark"],
            nearest=tag,
            distance_m=distances[tag],
            status="review",
        )
    return checks
