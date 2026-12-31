"""Choose and compare parallel split circuits for each measured thermal zone."""

from collections import defaultdict

from bsa.roomair import thermal_loads
from bsa.unit_selection import capacity

from . import geometry, joint, reach, siting, siting_search
from .service_zones import (
    sectors as sectors,
    circuits as circuits,
    bind as bind,
    policy as policy,
    mapping as mapping,
    labels as labels,
    mechanical as mechanical,
    thermal as thermal,
)


def select_count(room, index, total, prepared, els, survey, windows, b):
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
                group = siting_search.options(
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
            item = siting.select(c["zone"], b, slots[q["mount"]], q, scene, windows)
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
        {floor: dict(**siting.floor_result(chosen, b), **work)},
    )


def preserve(prior, groups, prepared, els, survey, windows, b):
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
        siting.retain(record, c["zone"], slots, scene, windows, b, group)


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
