"""Find straight service paths through selected, documented partition pairs.

The downstream host and every intervening room are verified again for each
individual pipe. A cabinet ray only shortlists possible passages.
"""

import math

from . import room_candidate, routed_air, service_topology
from .wall_geometry import partition as partition
from .route_geometry import hoods
from .sleeve_geometry import extents
from .passage_geometry import (
    path as path,
    review as review,
    shortlist as shortlist,
)
from .passage_offsets import (
    displaced as displaced,
    moves as moves,
    placements as placements,
)
from .passage_rules import (
    permitted as permitted,
    validate as validate,
)


def retained(plan, changes):
    """Only hold lengths on unrelated services when a route crosses rooms."""
    groups = plan.get("service_design", {}).get("groups", {})
    if not any(
        g.get("passage", {}).get("via")
        for unit in groups.values()
        for g in unit.values()
    ):
        return {}
    selected = plan["service_design"]["selected"]
    return {
        g["target"]: selected[g["target"]]["run_m"]
        for unit in groups.values()
        for g in unit.values()
        if g["passage"]["room"] not in changes
    }


def crossings(plan, key, locks):
    """Occupied strips of through pipes and their external maintenance bays."""
    if not locks:
        return []
    targets = {
        g["target"]
        for unit in plan["service_design"]["groups"].values()
        for g in unit.values()
        if g["target"] in locks
        and any(v["room"] == key for v in g["passage"].get("via", []))
    }
    if not targets:
        return []
    floor = plan["services"]
    lines = {k: r for k, r in floor["pipes"].items() if r["b"] in targets}
    equipment = {k: floor["equipment"][k] for k in sorted(targets)}
    return [
        dict(
            id="Held-" + k,
            kind="RETAINED_SERVICE",
            category="reserved",
            p=p,
            z=low,
            h=high - low,
        )
        for k, p, low, high in extents(equipment, lines)
    ]


def order(spec, rooms):
    """Lay out potential transit rooms first without renumbering any device."""
    return sorted(
        enumerate(sorted(rooms), 1),
        key=lambda row: "transit" in spec.get("plant", {}).get(row[1], {}),
    )


def context(spec, key, rooms, source, study):
    group = spec.get("plant", {}).get(key, {})
    if "transit" not in group:
        return None

    known = {
        k: v["initial"]
        for k, v in study["rooms"].items()
        if k != key and rooms[k]["floor"] == rooms[key]["floor"] and "initial" in v
    }
    circuits = set()
    devices = set()
    for item in known.values():
        names, _, nodes = service_topology.members(source, item["unit"], item)
        circuits.update(names)
        devices.update(nodes)
    prior = dict(nodes={}, ducts={})
    if circuits:
        network = dict(
            limits=spec["limits"],
            nodes={k: source["nodes"][k] for k in devices},
            circuits={k: source["circuits"][k] for k in circuits},
            fans={
                k: f
                for k, f in source["fans"].items()
                if set(f["circuits"]) <= circuits
            },
        )
        prior = routed_air.size_network(network)
    nearby = {k: v for k, v in source.get("services", {}).items() if k in devices}
    return rooms, prior, known, nearby


def alternatives(spec, rooms, origin, record, source):
    """Search away from the approaching bundle, retaining the ventilation pair.

    Use the current cabinet frame. The first band moves the new trunk clear
    of an inlet or outlet by one and a half spools. Refine the transverse
    offset in eighths of the brief's minimum run on both sides.
    """
    node = source["nodes"][record["unit"]]
    x, y = node["xyz"][:2]
    c, s = math.cos(node["angle"]), math.sin(node["angle"])
    dx, dy = x - rooms[origin]["p"].centroid.x, y - rooms[origin]["p"].centroid.y
    away = math.copysign(1.0, -dx * s + dy * c)
    # Prefer the side facing the interior for the cabinet service panel.
    face = (
        source.get("services", {})
        .get(record["unit"], {})
        .get("drain", {})
        .get("C", {})
        .get("tap_m")
    )
    sign = -math.copysign(1.0, (face[0] - x) * c + (face[1] - y) * s) if face else 1.0
    step = spec["min_run_m"]
    anchors = {}
    for side in record.get("ventilation", {}).values():
        hood = side["hood"]
        anchors[hood] = source["nodes"][hood]["xyz"]
    for advance in (sign * 1.5, 0, -sign * 1.5):
        for i in (12, 13, 11, 14, 10, 16, 8, 4):
            for side in (away, -away):
                yield (round(side * i * step / 8, 6), round(advance * step, 6), anchors)


def can_receive(room, origin, scene):
    """Only disturb the layout of a possible passage on the same level."""
    if (
        room["floor"] != origin["floor"]
        or room.get("ceiling_reserve")
        or room.get("soffit_edge")
    ):
        return False
    return any(
        w["kind"] == "WALL"
        and w["floor"] == room["floor"]
        and partition(room, w)
        and partition(origin, w)
        for w in scene
    )


def initial(spec, key, rooms, levels, source, study):
    """Retry one eligible neighbouring layout on an initial design only."""
    from copy import deepcopy

    def calc(target, existing, evidence, move=None):
        room = rooms[target]
        index = sorted(rooms).index(target) + 1
        rec = evidence["rooms"][target] = {}
        return room_candidate.local(
            spec,
            room,
            index,
            levels[room["floor"]],
            rec,
            hoods(existing),
            context=context(spec, target, rooms, existing, evidence),
            move=move,
        )

    try:
        return calc(key, source, study)
    except ValueError as first:
        rule = spec.get("plant", {}).get(key, {}).get("transit")
        old = study["rooms"][key]
        if not rule or not old.get("plant_holds"):
            raise
        changes = study.setdefault("passage_trials", [])
        trace = dict(room=key, reason=str(first), holds=old["plant_holds"], attempts=[])
        changes.append(trace)
        # Keep every surveyed boundary, approved passage, local device and hood
        # reservation. Empty room evidence removes just the other MEP systems
        # from context(). A diagnostic fit can never enter the issued network.
        probe = dict(rooms={})
        try:
            calc(key, source, probe)
        except ValueError as exc:
            holds = probe["rooms"][key].get("plant_holds")
            if holds:
                trace["origin_holds"] = holds
                raise ValueError(
                    f"No sampled service path for {key} even without adjacent equipment. "
                    "Check the origin layout, connections and permitted walls. "
                    + str(exc)
                ) from exc
        for neighbor in sorted(rule["rooms"]):
            if (
                neighbor not in study["rooms"]
                or rooms[neighbor]["floor"] != rooms[key]["floor"]
            ):
                continue
            former = study["rooms"][neighbor]["initial"]
            if not can_receive(
                rooms[neighbor], rooms[key], levels[rooms[key]["floor"]]
            ):
                continue
            if former["pairs"] != 1 or "transit" in spec.get("plant", {}).get(
                neighbor, {}
            ):
                continue
            names, _, devices = service_topology.members(source, former["unit"], former)
            clean = deepcopy(source)
            for field, marks in [
                ("nodes", devices),
                ("circuits", names),
                ("services", devices),
            ]:
                for mark in marks:
                    clean.get(field, {}).pop(mark, None)
            for fan, row in list(clean.get("fans", {}).items()):
                if set(row["circuits"]) & names:
                    del clean["fans"][fan]
            for offset in alternatives(spec, rooms, key, former, source):
                log = dict(neighbour=neighbor, move_m=list(offset[:2]))
                trace["attempts"].append(log)
                candidate = deepcopy(clean)
                trial = dict(rooms=study["rooms"].copy())
                try:
                    alternative = calc(neighbor, candidate, trial, offset)
                    for field, items in alternative.items():
                        candidate.setdefault(field, {}).update(items)
                    fitted = calc(key, candidate, trial)
                    match = trial["rooms"][key]["plant_choice"]
                    if not any(row["room"] == neighbor for row in match.get("via", ())):
                        raise ValueError(
                            "The alternative does not use this transit room"
                        )
                except ValueError as exc:
                    log["reason"] = str(exc)[:450]
                    continue
                mark = former["unit"]
                trace.update(
                    before=former,
                    after=trial["rooms"][neighbor]["initial"],
                    unit=mark,
                    before_xyz=source["nodes"][mark]["xyz"],
                    after_xyz=candidate["nodes"][mark]["xyz"],
                )
                log["chosen"] = True
                source.clear()
                source.update(candidate)
                study.update(trial)
                return fitted
        raise ValueError(
            "No clear passage for "
            + key
            + " within the tested cabinet and route options. "
            + str(first)
        ) from first
