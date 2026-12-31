"""Service sectors for identical split pairs sharing a mixed thermal room.

Sector boundaries allocate outlet coverage only. They never create room
separators, outdoor surfaces, occupancy or ventilation.
"""

import math
from collections import defaultdict
import shapely as sh
from shapely.affinity import affine_transform

from bsa.field import spaces
from bsa.roomair import thermal_loads
from bsa.unit_selection import capacity


def sectors(room, count):
    """Equal-area strips along the long axis. Keep only connected service areas."""
    p = spaces.polygon(room)
    if count == 1:
        return [p]
    _, _, u, v = spaces.frame(p)
    if (u if abs(u) >= abs(v) else v) < 0:
        u, v = -u, -v
    directed = affine_transform(p, [u, v, -v, u, 0, 0])
    x0, y0, x1, y1 = directed.bounds
    marks = [x0 - 1]
    for j in range(1, count):
        lo, hi = x0, x1
        for _ in range(45):
            x = (lo + hi) / 2
            clip = sh.box(x0 - 1, y0 - 1, x, y1 + 1)
            if directed.intersection(clip).area < p.area * j / count:
                lo = x
            else:
                hi = x
        marks.append((lo + hi) / 2)
    marks.append(x1 + 1)
    parts = []
    for a, b in zip(marks, marks[1:]):
        clip = affine_transform(sh.box(a, y0 - 1, b, y1 + 1), [u, -v, v, u, 0, 0])
        shape = p.intersection(clip)
        if (
            shape.geom_type != "Polygon"
            or not shape.is_valid
            or not math.isclose(shape.area * count, p.area, abs_tol=1e-7)
        ):
            raise ValueError("Review disconnected service sector " + room["key"])
        parts.append(shape)
    if p.symmetric_difference(sh.union_all(parts)).area > 1e-7:
        raise ValueError("Incomplete service coverage zones")
    return parts


def circuits(room, count, keys):
    result = []
    for i, (key, p) in enumerate(zip(keys, sectors(room, count), strict=True)):
        zone = dict(
            room,
            key=key,
            wkt=sh.to_wkt(p, rounding_precision=12),
            zone_key=room["key"],
            circuit_count=count,
            net_area_m2=room["net_area_m2"] / count,
        )
        result.append(dict(parent=room, zone=zone, count=count, index=i))
    return result


def bind(scene, zone, circuit, b):
    parent = circuit["parent"]
    count = circuit["count"]
    p = spaces.polygon(parent)
    if (
        zone != circuit["zone"]
        or zone["id"] != parent["id"]
        or count < 1
        or not p.buffer(1e-7).covers(spaces.polygon(zone))
    ):
        raise ValueError("Source room and circuit do not match")
    load = thermal_loads.duty(parent, b)
    scene["route_boundary"] = p
    scene["circuit_duty"] = {k: load[k] / count for k in capacity.DUTIES}


def policy(b):
    cfg = b.get("split") or {}
    if "parallel_service" not in cfg:
        return None
    p = cfg["parallel_service"]
    if (
        not isinstance(p, dict)
        or set(p) != {"basis", "source", "max_units_per_room"}
        or p["basis"] not in ("assumption", "project")
        or not isinstance(p["source"], str)
        or not p["source"].isascii()
        or len(p["source"]) > 160
        or not p["source"].isprintable()
        or not p["source"].strip()
        or type(p["max_units_per_room"]) is not int
        or not 2 <= p["max_units_per_room"] <= 8
    ):
        raise ValueError(
            "Specify source, basis and a parallel service limit from two to eight identical pairs per room"
        )
    if (
        cfg.get("all_storeys") is not True
        or cfg.get("whole_window") is not True
        or cfg.get("survey_bays_only")
        or cfg.get("low_tap_reach") is not True
        or cfg.get("low_fan_network", True) is not True
        or type(cfg.get("setout_tolerance_m")) not in (float, int)
        or not math.isfinite(cfg["setout_tolerance_m"])
        or cfg["setout_tolerance_m"] <= 0
        or not b.get("ifc", {}).get("scope")
    ):
        raise ValueError(
            "Parallel service requires IFC scope, whole-window noise, a set-out tolerance and low fan curves"
        )
    return p


def mapping(rooms, b, choices):
    """Reconstruct service regions from the original rooms and decision counts."""
    rules = policy(b)
    if not rules or not rooms or not isinstance(choices, list) or not choices:
        raise ValueError("Missing circuit policy, source rooms or decisions")
    limit = rules["max_units_per_room"]
    by = defaultdict(list)
    for q in choices:
        if not isinstance(q, dict) or not all(
            isinstance(q.get(k), str) for k in ("key", "zone_key")
        ):
            raise ValueError("Missing circuit identity")
        by[q["zone_key"]].append(q["key"])
    if (
        set(by) != {z["key"] for z in rooms}
        or len(by) != len(rooms)
        or len({q["key"] for q in choices}) != len(choices)
    ):
        raise ValueError("Missing parallel service room")
    result = []
    for i, room in enumerate(rooms):
        keys = by[room["key"]]
        if len(keys) > limit or keys != labels(room, i, len(rooms), len(keys), limit):
            raise ValueError("Invalid circuit count or identity " + room["key"])
        result.extend(circuits(room, len(keys), keys))
    if [c["zone"]["key"] for c in result] != [q["key"] for q in choices]:
        raise ValueError("Parallel service order changed")
    return result


def labels(room, index, total, count, limit):
    return [room["key"]] + [
        f"Z{total + index * (limit - 1) + j:03d}" for j in range(1, count)
    ]


def mechanical(levels, system):
    """Match circuit marks to service polygons for paths, plots and throw checks."""
    from bsa.roomair.survey import flatten

    if "circuit_map" in system:
        grouped = defaultdict(list)
        for part in system["circuit_map"]:
            grouped[part["zone"]["floor"]].append(part["zone"])
        levels = [dict(level, rooms=grouped[level["id"]]) for level in levels]
    return levels, flatten(levels)


def thermal(rooms, rows, b):
    """Simulate matched, synchronised circuits once per original enclosure.

    The aggregate catalogue exists only in memory for the single-speed annual
    template. The submitted equipment and native selections keep the unit rows.
    """
    if not policy(b):
        return rows, b
    parts = mapping(rooms, b, rows)
    grouped = defaultdict(list)
    for part, t in zip(parts, rows, strict=True):
        parent = part["parent"]
        q = thermal_loads.duty(parent, b)
        count = part["count"]
        if (
            t["room"] != parent["id"]
            or t["circuit_count"] != count
            or t.get("program") != (q.get("program") if part["index"] == 0 else None)
            or any(
                not math.isclose(t[k] * count, q[k], abs_tol=1e-5)
                for k in capacity.DUTIES
            )
        ):
            raise ValueError("Circuit load or occupancy allocation " + t["key"])
        grouped[parent["key"]].append(t)
    equivalent = []
    devices = {}
    for r in rooms:
        group = grouped[r["key"]]
        first = group[0]
        count = len(group)
        model = first["indoor"]
        device = next(d for d in b["devices"] if d[0] == model)
        pressure = first["balanced_pa"]
        if (
            not math.isfinite(pressure)
            or pressure <= 0
            or any(
                [t["indoor"], t["outdoor"]] != list(device[:2])
                or not math.isclose(t["q_lps"], device[5], abs_tol=1e-5)
                or not math.isclose(t["balanced_pa"], pressure, abs_tol=1e-5)
                for t in group
            )
        ):
            raise ValueError("Require matched pairs at equal high fan duty " + r["key"])
        name = f"{model} x{count}" if count > 1 else model
        devices[name] = [
            name,
            device[1],
            *[v * count for v in device[2:6]],
            *device[6:],
        ]
        equivalent.append(
            dict(
                key=r["key"],
                room=r["id"],
                indoor=name,
                unit_indoor=model,
                outdoor=device[1],
                circuits=[q["key"] for q in group],
                q_lps=sum(t["q_lps"] for t in group),
                balanced_pa=pressure,
                external_pa=first["external_pa"],
                **thermal_loads.duty(r, b),
            )
        )
    return equivalent, dict(b, devices=list(devices.values()))
