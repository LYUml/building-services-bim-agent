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


def select_count(room, index, total, prepared, els, survey, windows, b):
    from . import layout, reach

    key = room["key"]
    cfg = policy(b)
    maximum = cfg["max_units_per_room"]
    size = capacity.diagnose(thermal_loads.duty(room, b), b, room)
    attempts = []
    best = None
    for count in range(size["minimum_pairs"], maximum + 1):
        attempt = dict(pairs=count)
        attempts.append(attempt)
        try:
            parts = circuits(room, count, labels(room, index, total, count, maximum))
            groups = []
            for circuit in parts:
                group = layout.options(
                    circuit["zone"],
                    prepared["mounts"][key],
                    els[room["floor"]],
                    windows,
                    b,
                    survey=survey,
                    circuit=circuit,
                )
                valid = [v for v in group if v["ok"]]
                if not valid:
                    raise ValueError(
                        "No passing design-flow placement for " + circuit["zone"]["key"]
                    )
                groups.append(valid)
        except ValueError as exc:
            attempt.update(hold=str(exc))
            continue
        score = [min(reach.priority(v) for v in group) for group in groups]
        rank = (sum(s for s, _ in score), sum(n for _, n in score), count)
        attempt.update(
            best_fixed_misses=rank[0],
            best_network_misses=rank[1],
            indoor=groups[0][0]["row"]["indoor"],
            candidates=list(map(len, groups)),
        )
        if best is None or rank < best[0]:
            best = rank, groups
        if not any(rank[:2]):
            break
    if best is None:
        raise ValueError(
            f"No verified circuit layout for {key} within {maximum} pairs. {attempts}"
        )
    return best[1], dict(capacity=size, attempts=attempts)


def solve(prepared, els, survey, b, choices, prior):
    """Select on the entire floor or replay all decisions against the input IFC."""
    from . import layout, geometry, joint

    zones = prepared["zones"]
    if len(prepared["receivers"]) != 1:
        raise ValueError("Use simultaneous acoustic receivers for every circuit")
    floor, windows = next(iter(prepared["receivers"].items()))
    if not windows:
        raise ValueError("Parallel service needs surveyed receivers")
    if choices is None:
        history = {}
        groups = []
        for i, room in enumerate(zones):
            key = room["key"]
            groups_in_room, history[key] = select_count(
                room, i, len(zones), prepared, els, survey, windows, b
            )
            for group in groups_in_room:
                for item in group:
                    item["choice"]["zone_key"] = key
            groups.extend(groups_in_room)
        if prior is not None:
            preserve(prior, groups, prepared, els, survey, windows, b)
        if "balanced_ventilation" in b["split"]:
            from . import outdoor_fit

            chosen, work = outdoor_fit.choose(
                prepared, b, groups, preserve=prior is not None
            )
        else:
            chosen, work = joint.choose(
                groups,
                b["split"]["window_dba"],
                protect_flow=prior is None,
                preserve=prior is not None,
            )
        work["counts_considered"] = history
    else:
        chosen = []
        for c, q in zip(mapping(zones, b, choices), choices, strict=True):
            parent = c["parent"]
            slots = prepared["mounts"][parent["key"]]
            if type(q["mount"]) is not int or not 0 <= q["mount"] < len(slots):
                raise ValueError("Unknown parallel service station")
            scene = dict(geometry.geo(els[parent["floor"]]), survey=survey)
            bind(scene, c["zone"], c, b)
            item = layout.select(c["zone"], b, slots[q["mount"]], q, scene, windows)
            if not item["ok"]:
                raise ValueError("Failed parallel service option " + q["key"])
            chosen.append(item)
        work = dict(supplied=True)
    choices = [s["choice"] for s in chosen]
    rows = [s["row"] for s in chosen]
    for c, t in zip(mapping(zones, b, choices), rows, strict=True):
        t.update(zone_key=c["parent"]["key"], circuit_count=c["count"])
        if c["index"] == 0 and "room_program" in b:
            t["program"] = thermal_loads.duty(c["parent"], b)["program"]
    return (
        choices,
        rows,
        {s["row"]["key"]: s["route"] for s in chosen},
        {floor: dict(**layout.floor_result(chosen, b), **work)},
    )


def preserve(prior, groups, prepared, els, survey, windows, b):
    from . import geometry, revision

    for group, c in zip(
        groups,
        mapping(prepared["zones"], b, [g[0]["choice"] for g in groups]),
        strict=True,
    ):
        room = c["parent"]
        entry = prior[room["id"]]
        previous = entry["circuits"]
        if len(previous) != c["count"]:
            entry["reason"] = (
                "Change circuit count after capacity or air distribution review"
            )
            continue
        record = previous[c["index"]]
        slots = prepared["mounts"][room["key"]]
        scene = dict(geometry.geo(els[room["floor"]]), survey=survey)
        bind(scene, c["zone"], c, b)
        revision.retain(record, c["zone"], slots, scene, windows, b, group)


def previous(zones, choices, rows, routes, brief, b):
    """Only source room IDs identify groups. Mark changes require explicit reissue."""
    cfg = policy(brief)
    if cfg and cfg["max_units_per_room"] != policy(b)["max_units_per_room"]:
        raise ValueError("Keep the circuit numbering limit stable for revisions")
    parts = (
        mapping(zones, brief, choices)
        if cfg
        else [dict(zone=z, parent=z) for z in zones]
    )
    prior = {z["id"]: dict(zone=z, circuits=[]) for z in zones}
    for part, q, t in zip(parts, choices, rows, strict=True):
        room = part["parent"]
        key = part["zone"]["key"]
        if t["key"] != key or t["room"] != room["id"]:
            raise ValueError("Previous circuit identity changed")
        prior[room["id"]]["circuits"].append(
            dict(
                choice=dict(q, zone_key=room["key"]),
                slot=routes[key]["slot"],
                row=t,
                zone=part["zone"],
            )
        )
    return prior


def changes(prior, plan, digest):
    """Report removals and additions alongside the solver's count of new installations."""
    circuits = {}
    groups = {}
    for identifier, entry in prior.items():
        before = entry["circuits"]
        zone = entry["zone"]["key"]
        old = {v["choice"]["key"]: v for v in before}
        current = []
        changed = []
        for q, t in zip(plan["choices"], plan["rooms"], strict=True):
            if t["room"] != identifier:
                continue
            k = t["key"]
            if t["zone_key"] != zone or k in circuits:
                raise ValueError("Source room mapping changed during revision")
            record = old.get(k, {})
            candidate = record.get("candidate")
            kept = candidate == q
            panel = bool(
                not kept
                and candidate
                and dict(candidate, terminal=q.get("terminal", "TMRA"))
                == dict(q, terminal=q.get("terminal", "TMRA"))
            )
            reason = entry.get("reason") or record.get("reason")
            if not kept:
                changed.append(reason or "Joint clearance, distribution or noise")
            current.append(t)
            circuits[k] = dict(
                zone_key=zone,
                retained=kept,
                terminal_only=panel,
                duty_before=record.get("duty_before"),
                previous_choice=record.get("choice"),
                added=k not in old,
            )
        if not current:
            raise ValueError("Missing revised circuits " + zone)
        marks = [v["key"] for v in current]
        groups[zone] = dict(
            source_room=identifier,
            retained=not changed and list(old) == marks,
            before_keys=list(old),
            after_keys=marks,
            before_cooling_w=sum(v["row"]["cooling_w"] for v in before),
            after_cooling_w=sum(t["cooling_w"] for t in current),
            reason=f"{len(old)} to {len(current)} pairs. "
            + (
                ", ".join(dict.fromkeys(changed))
                if changed
                else "Prior layout remains feasible"
            ),
        )
    count = sum(f["minimum_replacements"] for f in plan["floors"].values())
    if (
        len(circuits) != len(plan["rooms"])
        or sum(not c["retained"] for c in circuits.values()) != count
    ):
        raise ValueError("Unreconciled circuit changes")
    return dict(
        previous_issue_sha256=digest,
        minimum_replacements=count,
        rooms=groups,
        circuits=circuits,
    )


def schedule(rows):
    grouped = defaultdict(list)
    for t in rows:
        grouped[t["zone_key"]].append(t)
    for key, group in grouped.items():
        t = group[0]
        yield [
            key,
            t["room"],
            str(len(group)),
            ", ".join(v["key"] for v in group),
            t["indoor"],
            f"{sum(v['q_lps'] for v in group):g}",
            *[
                str(round(sum(v[f] for v in group)))
                for f in ("cooling_w", "sensible_w", "heating_w")
            ],
        ]


def pages(rows, b, page, row, txt, ink, rust):
    cfg = policy(b)
    records = list(schedule(rows))
    for start in range(0, len(records), 12):
        page(
            "Room allocation and simultaneous duty",
            "Each circuit serves one equal-area sector. The native model and annual simulation retain the original room boundaries.",
        )
        xs = [40, 88, 157, 195, 457, 538, 600, 670, 741]
        row(
            123,
            xs,
            [
                "Room",
                "Source",
                "Pairs",
                "Circuit marks",
                "Indoor",
                "L/s",
                "Cool W",
                "Sens W",
                "Heat W",
            ],
            True,
        )
        for i, v in enumerate(records[start : start + 12]):
            row(146 + 19 * i, xs, v)
        txt(
            36,
            392,
            "Room totals before sizing margin. The model counts ventilation, internal gains and envelope exposure once per room.",
            10,
            ink,
            True,
        )
        txt(
            36,
            420,
            "One equivalent heat pump per mixed room. Matched units share the load equally at a common setpoint and cycle together at high fan speed.",
        )
        txt(
            36,
            446,
            "Flow, fan power and capacity add across units. Pressure and COP stay at single-unit values. Each outdoor unit uses the room duty hours.",
        )
        txt(
            36,
            472,
            "Verify synchronisation, air mixing, sound and occupied-zone speeds on site. Staging and interactions between jets remain unverified.",
            10,
            rust,
            True,
        )
        txt(36, 500, cfg["basis"].capitalize() + "    /    " + cfg["source"])


def verify_report(content, rows):
    text = " ".join(content.split())
    for record in schedule(rows):
        if text.count(" ".join(record)) != 1:
            raise ValueError("Check performance report circuit allocation " + record[0])
