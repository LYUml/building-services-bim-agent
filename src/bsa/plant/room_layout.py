"""Develop separate recirculation circuits from surveyed rooms and a load brief.

No geometry or routing decisions are read from the project as executable code.
The ordinary routed plan is the sole model, drawing and change source.
"""

from collections import Counter
from copy import deepcopy
from itertools import product
import math

import shapely as sh
from shapely import affinity

from bsa.field import spaces
from bsa.split_system import ifc_cells
from . import room_trees, routed_air, routed_context, room_thermal, routed_fans
from .routed_air import fields
from .wenta import number
from . import room_outdoor, room_plant
from . import room_outlets, routed_response

SCHEMA = "bsa.routed-layout/1"
SCOPE = "local_recirculation_only"
MAX_PAIRS = 6


def validate(spec, sha):
    fields(
        spec,
        "schema ifc_sha256 source service rooms loads clearance limits cp_j_kgk delta_k reserve_fraction max_plan_distance_m min_separation_m min_run_m run_k terminal joint units",
        "thermal fan_control ventilation plant exterior simulation supply_outlets",
    )
    if (
        spec["schema"] != SCHEMA
        or spec["ifc_sha256"] != sha
        or spec["service"] != (room_outdoor.SERVICE if "ventilation" in spec else SCOPE)
        or not isinstance(spec["source"], str)
        or not spec["source"].strip()
    ):
        raise ValueError(
            "Specify the IFC, layout assumptions and local recirculation scope with any separate ventilation"
        )
    if (
        not isinstance(spec["rooms"], dict)
        or not spec["rooms"]
        or not isinstance(spec["loads"], dict)
        or spec["rooms"].keys() != spec["loads"].keys()
    ):
        raise ValueError("One explicit room load basis per selected room required")
    if "thermal" in spec:
        room_thermal.validate(spec["thermal"], spec)
    if "ventilation" in spec:
        room_outdoor.validate(spec)
    if "plant" in spec:
        room_plant.validate(spec)
    if "exterior" in spec:
        from . import routed_exterior

        if not {"plant", "ventilation"} <= spec.keys():
            raise ValueError(
                "Specify outdoor equipment and balanced paths for exterior review"
            )
        routed_exterior.validate(spec["exterior"])
    if "simulation" in spec:
        from . import routed_envelope

        routed_envelope.validate(spec)
    for key, load in spec["loads"].items():
        routed_air.identity(key)
        if "thermal" in spec:
            fields(
                load,
                "sensible_w_m2 fixed_sensible_w min_m3h base_fraction roof_fraction",
                "people",
            )
            for name in ("base_fraction", "roof_fraction"):
                room_thermal.fraction(load[name], name)
            if "people" in load and (
                type(load["people"]) is not int or load["people"] < 1
            ):
                raise ValueError("Specify a positive room count")
        else:
            fields(load, "sensible_w_m2 fixed_sensible_w min_m3h")
        for k, v in load.items():
            number(v, k)
    for k in (
        "cp_j_kgk",
        "delta_k",
        "max_plan_distance_m",
        "min_separation_m",
        "min_run_m",
    ):
        number(spec[k], k, positive=True)
    for k in ("reserve_fraction", "run_k"):
        number(spec[k], k)
    number(spec["limits"]["rho"], "air density", positive=True)
    fields(spec["clearance"], "clearance_m free_m opening_head_m opening_margin_m")
    for k, v in spec["clearance"].items():
        number(v, k, positive=True)
    fields(spec["terminal"], "size selection loss_pa min_m3h max_m3h")
    fields(spec["joint"], "size selection")
    number(spec["terminal"]["min_m3h"], "minimum outlet duty")
    number(spec["terminal"]["max_m3h"], "maximum outlet duty", positive=True)
    number(spec["terminal"]["loss_pa"], "terminal loss")
    if spec["terminal"]["min_m3h"] > spec["terminal"]["max_m3h"]:
        raise ValueError("Terminal duty range")
    if not isinstance(spec["units"], list) or not 1 <= len(spec["units"]) <= 16:
        raise ValueError("Select 1 to 16 unit options for this search")
    names = set()
    if "fan_control" in spec:
        fields(
            spec["fan_control"],
            "basis source pressure_basis control rho added_filter_pa minimum_retained_fraction",
        )
    for u in spec["units"]:
        fields(
            u,
            "size selection sensible_w max_m3h fixed_pa available_pa reserve_pa access_m"
            + (" heating_w cooling_w latent_w" if "thermal" in spec else "")
            + (" fan_options" if "fan_control" in spec else ""),
            "access_sides",
        )
        if "access_sides" in u:
            sides = u["access_sides"]
            if (
                not isinstance(sides, list)
                or not sides
                or any(type(v) is not int or v not in (-1, 1) for v in sides)
                or len(set(sides)) != len(sides)
            ):
                raise ValueError("Specify distinct service sides as +1 or -1")
        if "fan_control" in spec:
            routed_fans.validate(
                dict(spec["fan_control"], circuits=[], options=u["fan_options"]),
                spec["limits"]["rho"],
                "room unit",
            )
        for k in ("fixed_pa", "reserve_pa"):
            number(u[k], k)
        for k in ("sensible_w", "max_m3h", "available_pa", "access_m"):
            number(u[k], k, positive=True)
        if "thermal" in spec:
            for f in ("cooling_w", "heating_w", "latent_w"):
                number(u[f], f, positive=True)
            if max(u["sensible_w"], u["latent_w"]) > u["cooling_w"]:
                raise ValueError("Check total and component cooling capacities")
        if u["selection"] in names:
            raise ValueError("Ambiguous unit choice")
        names.add(u["selection"])
    for r in [spec["terminal"], spec["joint"], *spec["units"]]:
        routed_air.vector(r["size"], True)
        s = r["selection"]
        if (
            not isinstance(s, str)
            or not s.isprintable()
            or not s.strip()
            or not s.isascii()
            or len(s) > 48
        ):
            raise ValueError("Supply short, distinct study product names")
    room_outlets.validate(spec)


def profiles(data, spec):
    selected = spec["rooms"]
    levels = spaces.parse(data)
    if any("cell" in r for r in selected.values()):
        rooms, _, _ = ifc_cells.resolve(
            data, selected, clearance_m=spec["clearance"]["clearance_m"]
        )
    else:
        by_guid = {
            r["guid"]: r
            for scene in levels.values()
            for r in scene
            if r["category"] == "area"
        }
        rooms = {}
        for k, r in selected.items():
            fields(r, "guid use")
            if r["guid"] not in by_guid:
                raise ValueError("Unknown room " + k)
            rooms[k] = by_guid[r["guid"]]
    if "thermal" in spec:
        room_thermal.conditions(data, rooms)
    return {k: dict(r, key=k) for k, r in rooms.items()}, levels


def requirement(spec, room):
    area = room["p"].area
    task = spec["loads"][room["key"]]
    w = area * task["sensible_w_m2"] + task["fixed_sensible_w"]
    thermal = {}
    if "thermal" in spec:
        thermal = room_thermal.evaluate(spec, room)
        w = thermal["design"]["sensible_w"]
    capacity = w * (1 + spec["reserve_fraction"])
    flow = 3600 * w / (spec["limits"]["rho"] * spec["cp_j_kgk"] * spec["delta_k"])
    # The additional capacity is held in reserve, not scheduled as airflow.
    q = max(flow, task["min_m3h"])
    if not math.isfinite(q + capacity) or q <= 0:
        raise ValueError("No positive room duty at " + room["key"])
    return dict(
        area_m2=area,
        load_w=w,
        required_w=capacity,
        required_m3h=q,
        **(dict(thermal=thermal) if thermal else {}),
    )


def access(cabinet, unit, outline, rows, gap, *, side=None):
    """Clear the full local end panel on either side orthogonal to the runs."""
    x, y, z = cabinet["xyz"]
    width, depth, h = unit["size"]
    for sign in unit.get("access_sides", (1, -1)):
        if side is not None and side != sign:
            continue
        a = x + sign * width / 2
        bay = affinity.rotate(
            sh.box(a, y - depth / 2, a + sign * unit["access_m"], y + depth / 2),
            cabinet["angle"],
            origin=(x, y),
            use_radians=True,
        )
        if outline.covers(bay) and all(p.distance(bay) >= gap - 1e-7 for p in rows):
            return dict(side=sign, depth_m=unit["access_m"], wkt=bay.wkt)
    raise ValueError("No clear end panel at unit")


def check(
    spec, room, plan, unit, unit_mark, members, scene, demand, *, side=None, panels=None
):
    """Use the same service and duty tests on the first layout and later edits."""
    gap = spec["clearance"]["clearance_m"]
    rows = routed_context.parts(plan, gap)
    usable = room["p"].buffer(-gap + 1e-7)
    if edge := room.get("soffit_edge"):
        usable = usable.difference(sh.from_wkt(edge["wkt"]))
    parts = []
    floor = room["z"] + spec["clearance"]["free_m"]
    limit = (
        room["z"] + room["h"] - room.get("ceiling_reserve", {}).get("depth_m", 0) - gap
    )
    for k, p, a, b in rows:
        if k not in members:
            continue
        if k in plan["ducts"] and plan["ducts"][k]["m"] < spec["min_run_m"] - 1e-7:
            raise ValueError("Insufficient straight length at " + k)
        if not usable.covers(p):
            raise ValueError("Outside room setback")
        if a < floor - 1e-6 or b > limit + 1e-6:
            raise ValueError("Headroom or ceiling reserve")
        parts.append((k, p, a, b))
    if routed_context.obstacles(plan, scene, parts, spec["clearance"]):
        raise ValueError("Local layout would cut a wall")
    u = plan["nodes"][unit_mark]
    z = u["xyz"][2]
    h = u["size"][2]
    blocked = [p for k, p, _, _ in parts if k != unit_mark]
    clear = []
    for sign in [side] if side is not None else unit.get("access_sides", (1, -1)):
        try:
            candidate = access(u, unit, usable, blocked, gap, side=sign)
            routed_context.obstacles(
                plan,
                scene,
                [("access", sh.from_wkt(candidate["wkt"]), z - h / 2, z + h / 2)],
                spec["clearance"],
            )
        except ValueError:
            continue
        clear.append(candidate)
        if panels is None:
            break
    if not clear:
        raise ValueError("No clear end panel at unit " + unit_mark)
    bay = clear[0]
    if panels is not None:
        panels.extend(clear)
    ends = {"S": [], "E": []}
    supply = []
    for tag in members & plan["nodes"].keys():
        node = plan["nodes"][tag]
        if node["kind"] != "terminal":
            continue
        (branch,) = [r for r in plan["ducts"].values() if tag in (r["a"], r["b"])]
        if (
            not spec["terminal"]["min_m3h"]
            <= branch["q"]
            <= spec["terminal"]["max_m3h"]
        ):
            raise ValueError("Terminal outside selected duty range at " + tag)
        ends[branch["system"]].append(tuple(node["xyz"][:2]))
        if branch["system"] == "S":
            supply.append(tag)
    q = plan["unit_m3h"][unit_mark]["S"]
    if (
        abs(q - plan["unit_m3h"][unit_mark]["E"]) > 0.01
        or q < demand["required_m3h"] - 1e-7
        or q > unit["max_m3h"] + 1e-7
        or not room_thermal.adequate(unit, demand)
    ):
        raise ValueError("Air duty or capacity at " + unit_mark)
    distance = room_trees.reach(room["p"], sorted(ends["S"]))
    separation = min(math.dist(a, b) for a in ends["S"] for b in ends["E"])
    if (
        separation < spec["min_separation_m"] - 1e-7
        or distance > spec["max_plan_distance_m"] + 1e-7
    ):
        raise ValueError("Supply reach or return separation at " + unit_mark)
    losses = [
        v["final"]["required_pa"]
        for v in plan["pressure"].values()
        if v["final"]["root"] == unit_mark
    ]
    drive = {}
    if "fan_control" in spec:
        (mark,) = [k for k, r in plan["fans"].items() if r["unit"] == unit_mark]
        fan = plan["fans"][mark]
        trial = fan["candidates"][fan["selected"]]
        minimum = spec["fan_control"]["minimum_retained_fraction"]
        if (
            fan["selected"] not in unit["fan_options"]
            or fan["minimum_retained_fraction"] != minimum
            or trial["retained_fraction"] < minimum - 1e-9
        ):
            raise ValueError("Room fan duty at " + unit_mark)
        drive["fan"] = dict(
            mark=mark,
            selected=fan["selected"],
            clean_pa=fan["clean"]["pressure_pa"],
            loaded_pa=fan["loaded"]["pressure_pa"],
            loaded_w=fan["loaded"]["electric_w"],
            retained_fraction=trial["retained_fraction"],
            minimum_retained_fraction=minimum,
        )
        if "supply_outlets" in spec:
            drive["outlets"] = room_outlets.assess(spec, room, plan, mark, supply)
    return dict(
        unit=unit_mark,
        **drive,
        selection=unit["selection"],
        sensible_w=unit["sensible_w"],
        pairs=len(ends["S"]),
        scheduled_m3h=q,
        max_plan_distance_m=distance,
        separation_m=separation,
        access=bay,
        worst_pa=max(losses),
        straight_m=sum(d["m"] for k, d in plan["ducts"].items() if k in members),
        joints=sum(
            n["kind"] == "joint" for k, n in plan["nodes"].items() if k in members
        ),
    )


def local(spec, room, index, scene, record, protected=(), *, context=None, move=None):
    from . import service_passage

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
            for pos in service_passage.displaced(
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


def develop(data, spec, sha, study):
    validate(spec, sha)
    rooms, levels = profiles(data, spec)
    source = {
        k: deepcopy(spec[k])
        for k in ("ifc_sha256", "source", "rooms", "clearance", "limits")
    }
    source.update(schema="bsa.routed-air/1", nodes={}, circuits={})
    if "exterior" in spec:
        source["exterior"] = deepcopy(spec["exterior"])
    study.update(
        schema="bsa.room-layout-study/1",
        brief=spec,
        rooms={},
        screening=(
            "Two assumed perimeter cases. Verify wall exposure, openings, occupancy, equipment ratings and separate outdoor air treatment. "
            if "thermal" in spec
            else "Applied room sensible loads. "
        )
        + (
            "Selected rooms with proposed separate ventilation only. Verify delivery, re-entry, treatment, throw, acoustics and annual performance."
            if "ventilation" in spec
            else "Recirculation only. No outdoor air, throw, acoustics or annual performance verified."
        ),
    )
    from . import service_passage

    for _, key in service_passage.order(spec, rooms):
        local_plan = service_passage.initial(spec, key, rooms, levels, source, study)
        for part, entries in local_plan.items():
            source.setdefault(part, {}).update(entries)
    return source


def audit(data, study, plan):
    """Recheck the complete model, including unaffected rooms, after every change."""
    spec = study["brief"]
    rooms, levels = profiles(data, spec)
    if rooms.keys() != study["rooms"].keys():
        raise ValueError("Room inventory changed during review")
    current = {}
    for key, r in study["rooms"].items():
        room = rooms[key]
        chosen = r["initial"]
        (unit,) = [u for u in spec["units"] if u["selection"] == chosen["selection"]]
        tag = chosen["unit"]
        circuits = {k for k, v in plan["pressure"].items() if v["final"]["root"] == tag}
        members = {
            v
            for name, run in plan["ducts"].items()
            if run["circuit"] in circuits
            for v in (name, run["a"], run["b"])
        }
        demand = requirement(spec, room)
        if demand.get("thermal") != r.get("thermal"):
            raise ValueError("Thermal evidence changed at " + key)
        current[key] = check(
            spec,
            room,
            plan,
            unit,
            tag,
            members,
            levels[room["floor"]],
            demand,
            side=chosen["access"]["side"],
        )
    if "ventilation" in spec:
        room_outdoor.audit(spec, rooms, levels, plan, current)
    if "plant" in spec or "intake_drain" in spec.get("ventilation", {}):
        room_plant.audit(spec, study, rooms, levels, current, plan)
    study["issued"] = current
    for _, item in room_outdoor.equipment(current):
        mark = item["unit"]
        node = plan["nodes"][mark]
        idx = node["floor"]
        name = "MA-" + mark
        bay = item["access"]
        height = node["size"][2]
        base = node["xyz"][2] - height / 2
        plan["levels"][idx]["objects"][name] = [
            dict(
                z=base,
                h=height,
                rings=[list(map(list, sh.from_wkt(bay["wkt"]).exterior.coords))],
            )
        ]
        bay.update(mark=f"AT Floor {idx + 1} {name}", z_m=base, height_m=height)
    plan["room_layout"] = study
    plan["source_pending"].append({"reason": study["screening"]})


def verify_bays(plan, observed):
    """Check the surveyed maintenance volumes in a fresh Revit process."""
    from .soffit_edge import check_solid

    expected = dict(room_outdoor.equipment(plan["room_layout"]["issued"]))
    by_mark = {row["mark"]: row for row in observed}
    if len(observed) != len(expected) or set(by_mark) != {
        r["access"]["mark"] for r in expected.values()
    }:
        raise ValueError("Missing or repeated maintenance zones")
    checked = {}
    for key, item in expected.items():
        bay = item["access"]
        rec = by_mark[bay["mark"]]
        check_solid(bay, rec, "maintenance space " + key)
        checked[key] = dict(
            id=rec["id"],
            unit=item["unit"],
            mark=rec["mark"],
            volume_m3=rec["volume_m3"],
        )
    return checked
