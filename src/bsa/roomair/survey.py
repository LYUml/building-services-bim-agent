"""Compile room polygons, glazing and outside faces before design. Coordinates in metres."""

import math
import shapely as sh
from bsa.field import spaces


def envelope(r, occupied, windows, *, physical=None):
    p = r["p"]
    if p.geom_type != "Polygon" or p.interiors:
        raise ValueError("Check connected room perimeter " + r["id"])
    q = sh.orient_polygons(p.simplify(0.008))
    if abs(q.area / p.area - 1) > 0.01:
        raise ValueError("Thermal perimeter simplification exceeds one percent")
    # Classify fixed-length sections and combine runs along a straight wall.
    edges = []
    coords = list(q.exterior.coords)
    for a, b in zip(coords, coords[1:]):
        length = math.dist(a, b)
        if length < 0.01:
            raise ValueError("Very short wall in " + r["id"])
        if physical is not None:
            from bsa.split_system.ifc_faces import edges as classified

            edges.extend(classified(a, b, physical))
            continue
        n = math.ceil(length / 0.2)
        dx, dy = [v - u for u, v in zip(a, b)]
        for j in range(n):
            t = (j + 0.5) / n
            outside = not sh.contains_xy(
                occupied,
                a[0] + dx * t + 0.5 * dy / length,
                a[1] + dy * t - 0.5 * dx / length,
            )
            end = (a[0] + dx * (j + 1) / n, a[1] + dy * (j + 1) / n) if j + 1 < n else b
            if not j or edges[-1]["out"] != outside:
                edges.append(
                    dict(
                        a=list(a if not j else edges[-1]["b"]),
                        b=list(end),
                        out=bool(outside),
                        glass=0.0,
                    )
                )
            else:
                edges[-1]["b"] = list(end)
    glass = sum(w["m2"] for w in windows)
    external = [e for e in edges if e["out"]]
    for e in external:
        e["length"] = math.dist(e["a"], e["b"])
    facade = sum(e["length"] for e in external)
    if glass > 0:
        # Prefer the measured window's facing and proximity. Keep all glass area.
        for w in windows:

            def cost(e):
                x, y = e["a"]
                u, v = e["b"]
                cosine = ((v - y) * w["east"] - (u - x) * w["north"]) / e["length"]
                return 3 * (1 - cosine) + sh.LineString([e["a"], e["b"]]).distance(
                    sh.Point(w["center"])
                )

            left = w["m2"]
            for e in sorted(external, key=cost):
                if w.get("thermal_only"):
                    from bsa.split_system.ifc_apertures import check_face

                    check_face(w, e, e["length"] * r["h"] * 0.9 - e["glass"])
                if e["length"] < 0.12:
                    continue
                extra = min(left, e["length"] * r["h"] * 0.90 - e["glass"])
                e["glass"] += extra
                left -= extra
                if left < 1e-7:
                    break
            if left > 0.0001:
                raise ValueError("Check facade assignment for " + r["id"])
    return dict(
        edges=edges,
        facade_m=facade,
        glass_m2=glass,
        windows=windows,
        net_area_m2=p.area,
        sim_area_m2=q.area,
    )


def prepare(m, b, *, scoped=False):
    levels = []
    scope = set(m["scope_ids"]) if scoped or b.get("split") else None
    if scope is not None and (not scope or len(scope) != len(m["scope_ids"])):
        raise ValueError("List distinct source rooms to retrofit")
    floors = spaces.parse(m)
    for floor, els in floors.items():
        occupied = [
            e
            for e in els
            if e["category"] == "area" and e["kind"] not in spaces.OUTDOOR
        ]
        if not occupied:
            continue
        served = sorted(
            [
                e
                for u in spaces.homes(els).values()
                for e in u
                if e["kind"] in b["kinds"]
            ],
            key=lambda e: e["id"],
        )
        if scope is not None:
            served = sorted(
                [e for e in occupied if e["id"] in scope and e["kind"] in b["kinds"]],
                key=lambda v: v["id"],
            )
            if not served:
                continue
        z = min(e["z"] for e in occupied)
        if any(abs(e["z"] - z) > 0.02 for e in served):
            raise ValueError("Split levels require review")
        poly = sh.union_all([e["p"] for e in occupied])
        sh.prepare(poly)
        exp = spaces.exposure(els, served)
        centres = {
            e["id"]: list(e["p"].centroid.coords[0])
            for e in els
            if e["kind"] == "WINDOW"
        }
        rooms = []
        walls = {e["guid"]: e for e in els if e["kind"] == "WALL" and "guid" in e}
        for r in served:
            wins = [dict(w, center=centres[w["id"]]) for w in exp[r["id"]]["windows"]]
            if m.get("thermal_openings"):
                from bsa.split_system import ifc_apertures

                wins = ifc_apertures.apply(m, r, wins)
            physical = None
            source = m.get("ifc_rooms", {}).get(r["id"], {})
            if "wall_boundaries" in source:
                from bsa.split_system.ifc_faces import partitions

                physical = partitions(r, walls, source["wall_boundaries"])
                if "connection_review" in source:
                    from bsa.split_system.ifc_connections import verify

                    review = source["connection_review"]
                    physical, live = verify(
                        r, walls, source["wall_boundaries"], review["segments"]
                    )
                    if (
                        any(review.get(k) != v for k, v in live.items())
                        or live["virtual_internal_m"] and not review.get("adiabatic_assumption")
                    ):
                        raise ValueError("Check IFC connection evidence for " + r["id"])
            rooms.append(
                dict(
                    id=r["id"],
                    unit=r["unit"],
                    kind=r["kind"],
                    floor=floor,
                    wkt=r["wkt"],
                    z=r["z"],
                    h=r["h"],
                    **envelope(r, poly, wins, physical=physical),
                )
            )
        levels.append(dict(id=floor, z=z, h=max(t["h"] for t in occupied), rooms=rooms))
    levels.sort(key=lambda e: e["z"])
    if not levels or not any(level["rooms"] for level in levels):
        raise ValueError("No served rooms")
    if any(a["z"] + a["h"] > c["z"] + 0.01 for a, c in zip(levels, levels[1:])):
        raise ValueError("Check overlapping storeys")
    i = 0
    for j, level in enumerate(levels):
        for r in level["rooms"]:
            i += 1
            r.update(index=j, key="Z%03d" % i, base=j == 0, roof=j == len(levels) - 1)
    if scope is not None:
        z_values = [
            e["z"]
            for v in floors.values()
            for e in v
            if e["category"] == "area" and e["kind"] not in spaces.OUTDOOR
        ]
        for r in flatten(levels):
            r.update(
                roof=r["z"] >= max(z_values) - 0.02, base=r["z"] <= min(z_values) + 0.02
            )
    if scope is not None and scope != {r["id"] for r in flatten(levels)}:
        raise ValueError("Missing or unqualified source room")
    if "room_program" in b:
        from .room_use import validate

        if scope is None:
            raise ValueError("Use a scoped brief for the occupied-room model")
        validate(b["room_program"], flatten(levels))
    return levels


def flatten(levels):
    return [r for level in levels for r in level["rooms"]]
