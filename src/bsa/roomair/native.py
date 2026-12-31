"""Mechanical families and independent native circuits in a measured room context."""

import math
from bsa.field import spaces
from .architecture import context as context, loops as loops
from .survey import flatten
from bsa.unit_selection.capacity import choose
from . import air_path, thermal_loads


def checked(rooms, rows, b, *, circuits=None):
    if len(rows) != len(rooms) or len({r["key"] for r in rows}) != len(rows):
        raise ValueError("Duplicate or missing room")
    by = {t["key"]: t for t in rows}
    result = []
    for i, r in enumerate(rooms):
        t = by[r["key"]]
        enclosure = None
        if circuits is not None:
            from bsa.split_system import service_zones

            part = circuits[i]
            scene = {}
            service_zones.bind(scene, r, part, b)
            loads = scene["circuit_duty"]
            enclosure = scene["route_boundary"]
            loads.update(zone_key=part["parent"]["key"], circuit_count=part["count"])
            if "room_program" in b and part["index"] == 0:
                loads["program"] = thermal_loads.duty(part["parent"], b)["program"]
            if any(
                t.get(k) != loads.get(k)
                for k in ("zone_key", "circuit_count", "program")
            ):
                raise ValueError("Circuit or room program mismatch " + r["key"])
        else:
            loads = thermal_loads.duty(r, b)
        row = choose(loads, b, r)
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
            **air_path.performance(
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


def system(m, levels, rows, b, *, service_rooms=None):
    from .circuits import layout

    rooms = flatten(levels) if service_rooms is None else service_rooms
    nodes, ducts = layout(rooms, rows, b)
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
    from bsa.plant.service_topology import terminal_branches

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
        from bsa.plant.service_topology import terminal_branches

        expect = [
            f"{k} D{items[branch]['mm']:g} {items[k]['airflow']:g} m3/h"
            for k, branch in terminal_branches(a).items()
        ]
        if sorted(expect) != sorted(" ".join(t.split()) for t in receipt["labels"]):
            raise ValueError("RVT ventilation or recirculation tags")
    elif sorted(labels) != sorted(receipt["labels"]):
        raise ValueError("RVT tags")
    return checked(rooms, measured, b, circuits=a.get("circuit_map"))
