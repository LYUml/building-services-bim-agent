"""Move one permitted outdoor-air pair after a quantified exterior failure.

The first-pass DX positions give a shortlist only. Every candidate has to
survive complete air, pipe, opening, access and exterior checks on its own.
"""

from copy import deepcopy
import heapq
import math

from . import room_layout, room_outdoor as outdoor, room_reselection
from . import routed_air, routed_exterior

MAX_TRIALS = 24
MAX_PAIRS = 4096


def pairs(spec, source, zone, index, scene, record, log):
    """Fit replacement paths against the actual room tree and all other hoods."""
    initial = record["initial"]
    names, _, devices = room_reselection.members(source, initial["unit"], None)
    local = routed_air.size_network(
        dict(
            nodes={k: source["nodes"][k] for k in devices},
            circuits={k: source["circuits"][k] for k in names},
            limits=spec["limits"],
        )
    )
    occupied, terminals = outdoor.room_space(local, initial["access"])
    marks = [outdoor.marks(index, kind)["H"] for kind in outdoor.PARTS]
    sides = outdoor.pool(
        spec, zone, index, scene, record, log, outdoor.hoods(source, marks)
    )
    options = {}
    for kind, opposite in (("intake", "E"), ("extract", "S")):
        options[kind] = [
            side
            for side in sides[kind]
            if outdoor.fits(spec, side, occupied, terminals[opposite])
        ]
    for incoming in options["intake"]:
        for outgoing in options["extract"]:
            info = outdoor.distances(spec, incoming, outgoing)
            if info is None:
                continue
            changes = {}
            for choice in (incoming, outgoing):
                hood = choice["result"]["hood"]
                pos = choice["network"]["nodes"][hood]["xyz"]
                if pos != source["nodes"][hood]["xyz"]:
                    changes[hood] = pos
            if not movable_pair(incoming, source):
                log["fixed_pair_orientation"] = log.get("fixed_pair_orientation", 0) + 1
                continue
            if changes:
                yield incoming, outgoing, changes, info


def movable_pair(incoming, source):
    """Attached DX may translate as a unit. Preserve its wall normal and depth."""
    row = incoming["result"]
    if "dx" not in source.get("services", {}).get(row["unit"], {}):
        return True
    old = source["nodes"]
    new = incoming["network"]["nodes"]

    def shift(k):
        return [a - b for a, b in zip(new[k]["xyz"], old[k]["xyz"], strict=True)]

    return (
        math.isclose(
            new[row["unit"]]["angle"],
            old[row["unit"]]["angle"],
            abs_tol=1e-9,
            rel_tol=0,
        )
        and math.dist(shift(row["unit"]), shift(row["hood"])) < 1e-7
    )


def translated(trial, incoming, changes):
    """Use the attached condenser location at this trial's copper length."""
    hood = incoming["result"].get("hood")
    if hood not in changes:
        return changes
    pairs = incoming["network"].get("services", {})
    group = pairs.get(incoming["result"].get("unit"), {})
    if "dx" not in group:
        return changes
    mark = group["dx"]["target"]
    start = trial["sources"]
    moved = [
        v + x - y
        for v, x, y in zip(
            start[mark]["xyz"], changes[hood], start[hood]["xyz"], strict=True
        )
    ]
    return {**changes, mark: moved}


def shortlist(spec, choices, examples, weather, log):
    """Cache common bearings. One complete DX arrangement must work at a time."""
    cache = {}
    rule = spec["exterior"]

    def compatible(a, b):
        label = tuple(a["xyz"] + a["size"] + b["xyz"] + b["size"])
        if label not in cache:
            try:
                path = routed_exterior.exposure({"emit": a, "in": b}, weather)[0]
                cache[label] = (
                    path["worst_h"] <= rule["max_aligned_h"]
                    and path["gap_m"] >= rule["intake_gap_m"] - 1e-7
                )
            except ValueError:
                cache[label] = False
        return cache[label]

    def screened():
        for i, (incoming, outgoing, changes, info) in enumerate(choices):
            if i >= MAX_PAIRS:
                log["pair_limit"] = True
                break
            log["pairs"] += 1
            for trial in examples:
                moved = translated(trial, incoming, changes)
                equip = {
                    k: dict(v, xyz=moved.get(k, v["xyz"]))
                    for k, v in trial["sources"].items()
                }
                if all(
                    compatible(a, b)
                    for a in equip.values()
                    if a["role"] != "OA"
                    for b in equip.values()
                    if b["role"] == "OA"
                ):
                    break
            else:
                log["wind_or_gap"] += 1
                continue
            watts = sum(q["result"]["loaded_w"] for q in (incoming, outgoing))
            cost = (
                len(changes),
                round(watts, 6),
                -round(info["hood_clear_m"], 6),
                -round(info["terminal_separation_m"], 6),
                i,
            )
            yield cost, incoming, outgoing, changes

    return heapq.nsmallest(MAX_TRIALS, screened(), key=lambda item: item[0])


def refit(data, source, study, weather, released, conflict, build, history):
    """Keep original inputs intact and swap the design only after a whole-system fit."""
    spec = study["brief"]
    rooms, levels = room_layout.profiles(data, spec)
    station = routed_exterior.weather(source, weather)
    before = conflict.rejected[0]
    history.update(first=before, rooms={}, trials=[])
    candidates = []
    for index, key in enumerate(sorted(rooms), 1):
        if key not in released or key not in outdoor.outdoor_rooms(spec):
            continue
        room = rooms[key]
        log = history["rooms"][key] = dict(pairs=0, wind_or_gap=0)
        variants = pairs(
            spec, source, room, index, levels[room["floor"]], study["rooms"][key], log
        )
        try:
            options = shortlist(spec, variants, conflict.rejected, station, log)
        except ValueError as exc:
            log["hold"] = str(exc)
            continue
        log["shortlist"] = len(options)
        candidates.extend(
            (rank, key, inlet, outlet, moved) for rank, inlet, outlet, moved in options
        )
    for _, key, inlet, outlet, moved in sorted(candidates, key=lambda item: item[:2])[
        :MAX_TRIALS
    ]:
        entry = dict(room=key, moved=moved)
        history["trials"].append(entry)
        change = deepcopy(source)
        trial = deepcopy(study)
        for side in (inlet, outlet):
            for field, items in side["network"].items():
                if not items.keys() <= change[field].keys():
                    raise ValueError("Replacement would change service identities")
                change[field].update(deepcopy(items))
        if "tap" in inlet:
            trial["rooms"][key]["intake_tap"] = deepcopy(inlet["tap"])
        try:
            plan = build(change)
            room_layout.audit(data, trial, plan)
        except ValueError as exc:
            entry["reason"] = str(exc)[:420]
            continue
        entry["selected"] = True
        # Compare at the issued copper lengths whenever a failed trial used
        # the same arrangement. Otherwise retain the initial complete route.
        runs = plan["exterior"]["options"][-1]["runs_m"]
        history["before"] = next(
            (r for r in conflict.rejected if r["runs_m"] == runs), before
        )
        plan["facade_recovery"] = history
        return change, trial, plan
    raise ValueError(
        f"No acceptable facade replacement within the one-room search. "
        f"Reviewed {len(history['trials'])} layouts. Initial hold / {conflict}"
    )
