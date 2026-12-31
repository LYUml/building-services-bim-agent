"""Enumerate and rank a single room's duty, cabinet, terminal and duct choices."""

from collections import Counter
from copy import deepcopy
from itertools import product
import math

from . import passage_offsets, room_outdoor, room_outlets, room_plant, room_thermal
from . import room_trees, routed_air, routed_fans, routed_response
from .room_clearance import check
from .room_thermal import requirement

MAX_PAIRS = 6


def local(spec, room, index, scene, record, protected=(), *, context=None, move=None):
    demand = requirement(spec, room)
    device = spec["terminal"]
    policy = spec["clearance"]
    rejects = Counter()
    fan_holds = {}
    choices = []
    trials = 0
    record.update(demand, holds=rejects, options=[])
    outdoor = None
    if room["key"] in room_outdoor.outdoor_rooms(spec):
        outdoor = room_outdoor.pool(spec, room, index, scene, demand, record, protected)
        if move is not None:
            anchors = move["hoods"] if isinstance(move, dict) else move[2]
            for kind, variants in outdoor.items():
                hood = room_outdoor.marks(index, kind)["H"]
                outdoor[kind] = [
                    row
                    for row in variants
                    if math.dist(row["network"]["nodes"][hood]["xyz"], anchors[hood])
                    <= 1e-6
                ]
    capacity = max(unit["sensible_w"] for unit in spec["units"])
    flow = max(
        (
            unit["max_m3h"]
            for unit in spec["units"]
            if room_thermal.adequate(unit, demand)
        ),
        default=0,
    )
    record.update(
        maximum_capacity_w=capacity,
        maximum_eligible_m3h=flow,
        maximum_terminal_m3h=MAX_PAIRS * device["max_m3h"],
    )
    if capacity < demand["required_w"]:
        raise ValueError(
            f"{room['key']} requires {demand['required_w']:.2f} W sensible with reserve. Largest offered unit provides {capacity:g} W"
        )
    if flow == 0:
        raise ValueError(
            "No single candidate meets the simultaneous sensible, latent, total cooling and heating duties at "
            + room["key"]
        )
    start = max(1, math.ceil(demand["required_m3h"] / device["max_m3h"]))
    if (
        start > MAX_PAIRS
        or max(demand["required_m3h"], start * device["min_m3h"]) > flow + 1e-8
    ):
        raise ValueError(
            f"{room['key']} requires {demand['required_m3h']:.3f} m3/h before rounding. Check the eligible unit limit of {flow:g} m3/h and {MAX_PAIRS} pairs at {device['max_m3h']:g} m3/h per terminal"
        )
    extras = spec.get("supply_outlets", {}).get("extra_m3h_per_outlet", [])
    for n, extra in product(range(start, MAX_PAIRS + 1), [0, *extras]):
        base = (
            math.ceil(10 * max(demand["required_m3h"] / n, device["min_m3h"]) - 1e-9)
            / 10
        )
        duty = round(base + extra, 1)
        if duty > device["max_m3h"] or duty * n > flow + 1e-8:
            rejects["Flow step above outlet or unit limit"] += 1
            continue
        for outlet, unit in product(
            room_outlets.eligible(spec, duty, rejects),
            sorted(spec["units"], key=lambda r: (r["sensible_w"], r["selection"])),
        ):
            if (
                not room_thermal.adequate(unit, demand)
                or n * duty > unit["max_m3h"] + 1e-8
            ):
                rejects["Undersized " + unit["selection"]] += 1
                continue
            max_h = max(
                d["size"][2]
                for d in [device, unit] + ([spec["joint"]] if n > 1 else [])
            )
            top = (
                room["z"]
                + room["h"]
                - room.get("ceiling_reserve", {}).get("depth_m", 0)
                - policy["clearance_m"]
            )
            floor = room["z"] + policy["free_m"]
            if top - floor < max_h - 1e-7:
                rejects["No vertical space for " + unit["selection"]] += 1
                continue
            plant = room["key"] in spec.get("plant", {})
            if outlet is not None:
                rule = spec["supply_outlets"]
                throw = room_outlets.duty(rule["options"][outlet], duty)["t50_m"]
            for pos in passage_offsets.displaced(
                room["p"],
                n,
                unit,
                spec,
                plant,
                move,
                "transit" in spec.get("plant", {}).get(room["key"], {}),
            ):
                # Every station on this local tree has the same scheduled
                # flow. A clean shortfall cannot be repaired by resizing
                # ducts for that same layout and controlled volume.
                if (
                    outlet is not None
                    and throw / pos["radius"] < rule["min_reach_fraction"] - 1e-8
                ):
                    rejects["Short throw / " + outlet + " / clean layout"] += 1
                    continue
                for tree in room_trees.trees(
                    pos["stations"], pos["bands"], pos["offset"], duty
                ):
                    trials += 1
                    partial, predicted = room_trees.make(
                        room, index, spec, unit, pos, tree, (top + floor) / 2
                    )
                    if "fan_control" in spec:
                        partial["fans"] = {
                            f"F{index:02d}": dict(
                                spec["fan_control"],
                                circuits=sorted(partial["circuits"]),
                                options=unit["fan_options"],
                            )
                        }
                    try:
                        room_outlets.apply(spec, partial, outlet)
                        network = dict(partial, limits=spec["limits"])
                        plan = routed_air.size_network(network)
                        if outlet is not None:
                            routed_response.evaluate(network, plan)
                        if any(
                            abs(plan["ducts"][tag]["q"] - q) > 0.001
                            for tag, q in predicted.items()
                        ):
                            raise ValueError("Route and pressure tree duties disagree")
                        members = set(plan["nodes"]) | set(plan["ducts"])
                        alternatives = []
                        result = check(
                            spec,
                            room,
                            plan,
                            unit,
                            "U" + f"{index:02d}",
                            members,
                            scene,
                            demand,
                            panels=alternatives if plant or outdoor else None,
                        )
                    except ValueError as exc:
                        rejects[str(exc)] += 1
                        if isinstance(exc, routed_fans.FanSelectionError):
                            sample = fan_holds.setdefault(
                                exc.stage, dict(count=0, example=str(exc))
                            )
                            sample["count"] += 1
                        continue
                    metrics = {k: v for k, v in result.items() if k != "access"}
                    metrics.update(
                        candidate=trials, angle=pos["angle"], offset_m=pos["offset"]
                    )
                    if "cross_feed" in pos:
                        metrics["cross_feed"] = pos["cross_feed"]
                    if "translate_m" in pos:
                        metrics["translate_m"] = pos["translate_m"]
                    record["options"].append(metrics)
                    if "shift_m" in pos:
                        metrics["shift_m"] = pos["shift_m"]
                    if pos.get("aligned"):
                        metrics["aligned"] = True
                    score = (
                        unit["sensible_w"],
                        int("shift_m" in pos),
                        round(result.get("fan", {}).get("loaded_w", 0), 5),
                        result["joints"],
                        round(result["straight_m"], 5),
                        round(result["worst_pa"], 5),
                        round(result["max_plan_distance_m"], 5),
                        trials,
                    )
                    choices.append((score, partial, result))
                    if outdoor or room["key"] in spec.get("plant", {}):
                        for panel in alternatives[1:]:
                            choices.append(
                                (score, deepcopy(partial), dict(result, access=panel))
                            )
        if choices and room["key"] in spec.get("plant", {}):
            choices = room_plant.select(
                spec, room, index, scene, choices, outdoor, record, context
            )
            if not choices:
                rejects["No room layout with exterior plant and gravity route"] += 1
        elif choices and outdoor:
            choices = room_outdoor.select(spec, choices, outdoor, record)
            if not choices:
                rejects["No paired ventilation route clear of the local system"] += 1
        if choices:
            break
    record.update(trials=trials)
    if not choices:
        why = (
            rejects.most_common(1)[0][0]
            if rejects
            else "No room pattern within the distance and pair limits"
        )
        if fan_holds:
            record["fan_holds"] = fan_holds
            summary = [
                f"{s['count']} layouts {stage}. Example {s['example']}"
                for stage, s in fan_holds.items()
            ]
            if not any(s["example"] == why for s in fan_holds.values()):
                summary.append("Most frequent hold / " + why)
            why = " / ".join(summary)
        if holds := record.get("plant_holds"):
            # A viable fan may already have reached plant routing. Keep those
            # physical failures ahead of the other rejected fan candidates.
            issues = [message for message, _ in Counter(holds).most_common(3)]
            why = "Plant routing / " + " / ".join([*issues, why])
        raise ValueError("No feasible local layout for " + room["key"] + " / " + why)
    score, selected, metrics = min(choices, key=lambda row: row[0])
    record.update(selected=score[-1], initial=metrics)
    return selected
