"""Mechanical families and independent native circuits in a measured room context."""

import math
import shapely as sh
from bsa.field import spaces
from .survey import flatten
from . import design


def checked(rooms, rows, b, *, circuits=None):
    if len(rows) != len(rooms) or len({r["key"] for r in rows}) != len(rows):
        raise ValueError("Duplicate or missing room")
    by = {t["key"]: t for t in rows}
    result = []
    for i, r in enumerate(rooms):
        t = by[r["key"]]
        enclosure = None
        if circuits is not None:
            from bsa.split_system import parallel

            part = circuits[i]
            scene = {}
            parallel.bind(scene, r, part, b)
            loads = scene["circuit_duty"]
            enclosure = scene["route_boundary"]
            loads.update(zone_key=part["parent"]["key"], circuit_count=part["count"])
            if "room_program" in b and part["index"] == 0:
                loads["program"] = design.duty(part["parent"], b)["program"]
            if any(
                t.get(k) != loads.get(k)
                for k in ("zone_key", "circuit_count", "program")
            ):
                raise ValueError("Circuit or room program mismatch " + r["key"])
        else:
            loads = design.duty(r, b)
        row = design.choose(loads, b, r)
        if (r["id"], row[0], row[1]) != (t["room"], t["indoor"], t["outdoor"]):
            raise ValueError("Equipment or source mismatch " + r["key"])
        coords = t["coords"]
        if len(coords) != 4 or not all(
            type(v) in (int, float) and math.isfinite(v) for v in coords
        ):
            raise ValueError("Invalid location")
        expected = dict(
            q_lps=row[5],
            diameter_mm=row[8],
            **loads,
            **design.performance(
                r,
                b,
                row,
                coords,
                terminal=t.get("terminal", "TMRA"),
                enclosure=enclosure,
            ),
        )
        for name, tol in dict(
            q_lps=0.01,
            diameter_mm=0.01,
            cooling_w=1,
            sensible_w=1,
            latent_w=1,
            heating_w=1,
            t50_m=0.01,
            external_pa=0.1,
            coverage=0.005,
            throw_ratio=0.005,
        ).items():
            if not math.isclose(t[name], expected[name], abs_tol=tol):
                raise ValueError("Check " + r["key"] + " " + name)
        result.append(
            dict(
                key=r["key"],
                room=r["id"],
                indoor=row[0],
                outdoor=row[1],
                coords=coords,
                **expected,
            )
        )
    return result


def loops(p):
    q = sh.orient_polygons(sh.remove_repeated_points(p.simplify(0.003), 0.002))
    if q.is_empty or not q.is_valid or abs(q.area - p.area) > 0.01 * p.area + 0.002:
        raise ValueError("Review boundary")
    return [sh.get_coordinates(r).tolist() for r in (q.exterior, *q.interiors)]


def _wall_rings(p):
    rings = loops(p)
    solid = sh.Polygon(rings[0], rings[1:])
    if (
        solid.minimum_clearance < 0.002 - 1e-8
        or solid.symmetric_difference(p).area > 1e-7
    ):
        raise ValueError("Review narrow edges at adjacent wall openings")
    return rings


def _wall_columns(outline, z, top, cuts):
    """Do not project a window jamb through a service opening above it."""
    cuts = list(cuts)
    try:
        return list(_wall_fragments(outline, z, top, cuts))
    except ValueError:
        # Keep the entire clear lintel in one solid. A seam halfway up it
        # can leave a sub-tolerance segment at the end of a readback ray.
        low = z
        groups = []
        batch = []
        end = z
        for cut in sorted(cuts, key=lambda row: row["z"]):
            if cut["z"] >= top or cut["z"] + cut["h"] <= z:
                continue
            if batch and cut["z"] - end >= 0.002:
                groups.append((low, end, batch))
                groups.append((end, cut["z"], []))
                low = cut["z"]
                batch = []
            batch.append(cut)
            end = max(end, cut["z"] + cut["h"])
        if not groups:
            raise
        groups.append((low, top, batch))
        return [
            row
            for base, cap, group in groups
            for row in _wall_fragments(outline, base, cap, group)
        ]


def _wall_fragments(outline, z, top, cuts):
    """Resolve close elevations locally without discarding a whole wall band.

    Each fragment carries only the vertical voids that actually cover it.
    Overlapping footprints may have several openings above one another.
    """
    parts = [(outline, ())]
    for cut in cuts:
        lo, hi = max(z, cut["z"]), min(top, cut["z"] + cut["h"])
        if hi <= lo:
            continue
        frame = cut["p"].buffer(0.002, join_style="mitre")
        updated = []
        for polygon, voids in parts:
            overlap = polygon.intersection(frame)
            if overlap.area < 1e-10:
                updated.append((polygon, voids))
                continue
            for shape, spans in (
                (polygon.difference(frame), voids),
                (overlap, (*voids, (lo, hi))),
            ):
                for p in sh.get_parts(shape):
                    if p.geom_type == "Polygon" and p.area > 1e-10:
                        updated.append((p, spans))
        parts = updated
    for p, voids in parts:
        bottom = z
        for low, high in sorted(voids) + [(top, top)]:
            if low > bottom + 1e-8:
                if low - bottom < 0.002:
                    raise ValueError("Review thin wall material between openings")
                yield dict(z=bottom, h=low - bottom, rings=_wall_rings(p))
            bottom = max(bottom, high)


def context(level, els):
    bounds = []
    for r in level["rooms"]:
        p = spaces.polygon(r)
        bounds.append(
            dict(
                key=r["key"],
                seed=list(spaces.seed(p).coords[0]),
                h=r["h"],
                kind=r["kind"],
                ring=loops(p)[0],
            )
        )
    objects = dict(WALL=[], WINDOW=[], DOOR=[], COLUMN=[])
    openings = [e for e in els if e["category"] == "opening"]
    for e in els:
        name = e["kind"].replace("ENTRANCE_DOOR", "DOOR")
        if name not in objects:
            continue
        z = e["z"]
        top = z + e["h"]
        cuts = [o for o in openings if name == "WALL" and o["p"].intersects(e["p"])]
        zs = sorted(
            {
                z,
                top,
                *[h for o in cuts for h in (o["z"], o["z"] + o["h"]) if z < h < top],
            }
        )
        if cuts and any(high - low < 0.002 for low, high in zip(zs, zs[1:])):
            objects[name].extend(_wall_columns(e["p"], z, top, cuts))
            continue
        for low, high in zip(zs, zs[1:]):
            shape = e["p"]
            for o in cuts:
                if o["z"] <= (low + high) * 0.5 <= o["z"] + o["h"]:
                    shape = shape.difference(o["p"].buffer(0.002, join_style="mitre"))
            if name in ("DOOR", "WINDOW"):
                # Slim infill at each opening so the host shows the separate frames.
                shape = shape.difference(shape.buffer(-0.032, join_style="mitre"))
            for p in sh.get_parts(shape):
                if p.geom_type != "Polygon" or p.area <= 1e-10:
                    continue
                if not cuts and p.area < 0.0005:
                    continue
                rings = _wall_rings(p) if cuts else loops(p)
                objects[name].append(dict(z=low, h=high - low, rings=rings))
    return dict(h=level["h"], z=level["z"], boundaries=bounds, objects=objects)


def system(m, levels, rows, b, *, service_rooms=None):
    nodes = {}
    ducts = {}
    rooms = flatten(levels) if service_rooms is None else service_rooms
    for r, t in zip(rooms, rows, strict=True):
        sx, sy, rx, ry = t["coords"]
        length = math.hypot(sx - rx, sy - ry)
        x = (sx + rx) / 2
        y = (sy + ry) / 2
        z = r["z"] + r["h"] - 0.22
        u = (sx - rx) / length
        v = (sy - ry) / length

        def point(dist):
            return [x + u * dist, y + v * dist, z]

        j = r["key"][1:]
        name = "U" + j
        device = next(q for q in b["devices"] if q[0] == t["indoor"])
        q = round(t["q_lps"] * 3.6, 4)
        args = dict(floor=r["index"], angle=math.atan2(v, u))
        nodes[name] = dict(
            kind="AHU",
            xyz=point(0),
            size=[0.9, max(0.90, device[7] / 1000 + 0.15), 0.44],
            selection=t["indoor"] + " / " + t["outdoor"],
            **args,
        )
        for supply in (True, False):
            sign = 1 if supply else -1
            key = ("S" if supply else "R") + j
            endpoint = sign * length / 2
            nodes[key] = dict(
                kind="terminal",
                xyz=point(endpoint),
                size=[0.52, 0.52, 0.44],
                selection=t.get("terminal", "TMRA") if supply else "Return",
                label=[x - 0.8, y + 0.94, z],
                **args,
            )
            if supply and t.get("terminal", "TMRA") != "TMRA":
                from bsa.split_system.terminals import assembly

                node = nodes[key]
                node["diffuser"] = assembly(
                    t["diameter_mm"], node["size"], name=t["terminal"]
                )
            service = "S" if supply else "E"
            ducts["B" + key] = dict(
                a=name if supply else key,
                b=key if supply else name,
                system=service,
                circuit=r["key"] + service,
                mm=t["diameter_mm"],
                q=q,
                start=point(0.45 if supply else endpoint + 0.26),
                end=point(endpoint - 0.26 if supply else -0.45),
            )
    floors = spaces.parse(m)
    return dict(
        nodes=nodes,
        ducts=ducts,
        levels=[context(lv, floors[lv["id"]]) for lv in levels],
    )


def check_diffuser(node, record):
    """Read face and neck dimensions from native solids, not type comments."""
    detail = node["diffuser"]
    top = node["size"][2] * 500
    bottom = -top - detail.get("extension_mm", 0)
    collar = bottom + detail["above_mm"]
    base = collar - detail["neck_length_mm"]
    solids = record["diffuser_solids_mm"]
    for width, z0, z1, factor in (
        (detail["face_mm"], bottom - detail["projection_mm"], base, 1),
        (detail["neck_mm"], base, collar, math.pi / 4),
        (node["size"][0] * 1000 - 24, collar, top - 12, 1),
    ):
        if (
            sum(
                math.dist(row[:4], (width, width, z0, z1)) < 0.1
                and (row[5] >= 2 if factor != 1 else row[5] == 0)
                # Solid.Volume approximates some curved bodies. The rim
                # diameters above are independently measured at both ends.
                and math.isclose(row[4], width**2 * (z1 - z0) * factor, rel_tol=1e-4)
                for row in solids
            )
            != 1
        ):
            raise ValueError("Reopened diffuser envelope " + record["mark"])
    plate = detail.get("inlet_mm", 254) + 20
    if (
        len(solids) != 4
        or sum(
            math.dist(v[:4], (18, plate, collar + detail["plate_gap_mm"], plate / 2))
            < 0.1
            for v in solids
        )
        != 1
    ):
        raise ValueError("Reopened inlet clearance " + record["mark"])


def verify_air(a, rooms, receipt, *, shared=False):
    from bsa.plant.air_tables import terminal_branches

    branches = terminal_branches(a)
    items = receipt["items"]
    if (
        set(items) != set(a["nodes"]) | set(a["ducts"])
        or len(items) != receipt["editable"]
        or len({o["uid"] for o in items.values()}) != len(items)
    ):
        raise ValueError("Inventory or editability")
    if len(receipt["views"]) != len(a["levels"]) + 1 or set(receipt["fields"]) != {
        "Mark",
        "System Name",
        "Diameter",
        "Flow",
        "Length",
    }:
        raise ValueError("Duct schedule")
    survey = receipt["survey"]
    if set(survey["areas"]) != {r["key"] for r in rooms}:
        raise ValueError("Native room inventory")
    context = {
        f"AT Floor {i + 1} {name}"
        for i, lv in enumerate(a["levels"])
        for name, v in lv["objects"].items()
        if v
    }
    if set(survey["context"]) != context:
        raise ValueError("Missing building context")
    for k, o in items.items():
        if o["mark"] != k or o["pinned"]:
            raise ValueError("Locked or changed " + k)
        if k in a["nodes"]:
            node = a["nodes"][k]
            if (
                math.dist(o["xyz"], node["xyz"]) > 0.0002
                or math.cos(o["rotation"] - node["angle"]) < 0.999999
                or o["selection"] != node["selection"]
            ):
                raise ValueError("Position or equipment " + k)
            if node["kind"] == "terminal":
                if "diffuser" in node:
                    check_diffuser(node, o)
                if (
                    not o["writable_flow"]
                    or abs(o["airflow"] - a["ducts"][branches[k]]["q"]) > 0.01
                    or len(o["ports"]) != 1
                ):
                    raise ValueError("Terminal " + k)
            elif len(o["ports"]) != (
                sum(k in (d["a"], d["b"]) for d in a["ducts"].values()) if shared else 2
            ):
                raise ValueError("Unit " + k)
    for name, d in a["ducts"].items():
        row = items[name]
        if (
            len(row["ports"]) != 2
            or row["system"] != "AT-" + d["circuit"]
            or abs(row["m"] - math.dist(d["start"], d["end"])) > 0.0002
            or abs(row["mm"] - d["mm"]) > 0.01
            or abs(row["q"] - d["q"]) > 0.01
        ):
            raise ValueError("Duct " + name)
        for key, loc, forward in [
            (d["a"], d["start"], True),
            (d["b"], d["end"], False),
        ]:
            for x, y, sign in [(name, key, forward), (key, name, not forward)]:
                ok = [
                    p
                    for p in items[x]["ports"]
                    if p["connected"]
                    and p["owners"] == [y]
                    and p["direction"] == ("In" if sign else "Out")
                    and abs(p["flow"] - d["q"]) < 0.01
                    and abs(p["mm"] - d["mm"]) < 0.01
                    and math.dist(p["xyz"], loc) < 0.0002
                ]
                if len(ok) != 1:
                    raise ValueError("Physical port " + x + " to " + y)
    return items, survey


def audit(a, rooms, rows, b, receipt):
    direct = "balanced_ventilation" in a
    items, survey = verify_air(a, rooms, receipt, shared=direct)
    measured = []
    labels = []
    for r in rooms:
        if abs(survey["areas"][r["key"]] / r["net_area_m2"] - 1) > 0.01:
            raise ValueError("Room area " + r["key"])
    if "circuit_map" in a:
        rooms = [c["zone"] for c in a["circuit_map"]]
    for r, t in zip(rooms, rows, strict=True):
        k = r["key"]
        j = k[1:]
        s = items["S" + j]
        ret = items["R" + j]
        actual = dict(
            t,
            coords=s["xyz"][:2] + ret["xyz"][:2],
            q_lps=s["airflow"] / 3.6,
            diameter_mm=items["BS" + j]["mm"],
        )
        measured.append(actual)
        labels.append(f"{k}   D{actual['diameter_mm']:g}\r{s['airflow']:g} m3/h")
    if direct:
        from bsa.plant.air_tables import terminal_branches

        expect = [
            f"{k} D{items[branch]['mm']:g} {items[k]['airflow']:g} m3/h"
            for k, branch in terminal_branches(a).items()
        ]
        if sorted(expect) != sorted(" ".join(t.split()) for t in receipt["labels"]):
            raise ValueError("RVT ventilation or recirculation tags")
    elif sorted(labels) != sorted(receipt["labels"]):
        raise ValueError("RVT tags")
    return checked(rooms, measured, b, circuits=a.get("circuit_map"))
