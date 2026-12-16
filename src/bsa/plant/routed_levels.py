"""Bounded changes of elevation for explicitly movable recirculation systems."""

from copy import deepcopy
import math

import shapely as sh

from . import routed_air, routed_context, wenta


def components(source, unit):
    circuits = {k: c for k, c in source["circuits"].items() if c["unit"] == unit}
    if (
        not circuits
        or {c["system"] for c in circuits.values()} != {"S", "E"}
        or unit in source.get("services", {})
    ):
        raise ValueError(
            "Only independent supply and return units without pipe connections can be lowered. Check "
            + unit
        )
    runs = {m: r for c in circuits.values() for m, r in c["ducts"].items()}
    nodes = {r[end] for r in runs.values() for end in ("a", "b")}
    if any(
        source["nodes"][tag]["kind"] not in ("AHU", "terminal", "joint")
        for tag in nodes
    ):
        raise ValueError("Fixed external or inline equipment on " + unit)
    return circuits, runs, nodes


def limits(old, order):
    """A ceiling-only change retains the issued architectural room boundaries."""
    if not order.get("ceiling_reserves"):
        raise ValueError("A lowering allowance requires an overhead change")
    rooms = {value: key for key, value in old["room_numbers"].items()}
    faces = {}
    for level in old["levels"]:
        for boundary in level["boundaries"]:
            name = rooms[boundary["key"]]
            if name in order["ceiling_reserves"]:
                spec = order["ceiling_reserves"][name]
                z = wenta.number(spec["depth_m"], "reserved depth", positive=True)
                if type(spec["soffit_m"]) not in (float, int) or not math.isfinite(
                    spec["soffit_m"]
                ):
                    raise ValueError("Invalid soffit for " + name)
                floor = level["z"]
                faces[name] = (
                    sh.Polygon(boundary["ring"]),
                    floor,
                    floor + boundary["h"],
                    spec["soffit_m"] - z,
                )
    if faces.keys() != order["ceiling_reserves"].keys():
        raise ValueError("Missing previous ceiling room")
    return faces


def translate(source, nodes, circuits, distance):
    def moved(xyz):
        return [xyz[0], xyz[1], xyz[2] - distance]

    for tag in nodes:
        row = source["nodes"][tag]
        row["xyz"] = moved(row["xyz"])
        if "label" in row:
            row["label"] = moved(row["label"])
    for key in circuits:
        for item in source["circuits"][key]["ducts"].values():
            for cap in ("start", "end"):
                if cap in item:
                    item[cap] = moved(item[cap])


def adjust(source, previous, order):
    """Recheck the full revised source after moving only explicitly released units."""
    if "max_drop_m" not in order:
        return source, {}
    allowance = order["max_drop_m"]
    if not isinstance(allowance, dict) or not allowance:
        raise ValueError("Specify maximum lowering in metres for released units")
    _, old, native = previous
    areas = limits(old, order)
    sizing = routed_air.size_network(source)
    gap = source["clearance"]["clearance_m"]
    free = source["clearance"]["free_m"]
    current = deepcopy(source)
    decisions = {}
    for unit, budget in sorted(allowance.items()):
        wenta.number(budget, "maximum lowering at " + unit, positive=True)
        circuits, ducts, nodes = components(source, unit)
        members = nodes | ducts.keys()
        locks = set(order.get("fixed_joints", [])) | {
            m for m, r in order["terminals"].items() if "xyz" in r
        }
        if nodes & locks or any(
            native["items"][m].get("pinned") is not False for m in members
        ):
            raise ValueError(
                "Cannot lower a fixed or explicitly positioned member of " + unit
            )
        if len({source["nodes"][m]["floor"] for m in nodes}) != 1 or any(
            abs(sizing["ducts"][m]["start"][2] - sizing["ducts"][m]["end"][2]) > 1e-8
            for m in ducts
        ):
            raise ValueError("Cannot lower risers on " + unit)
        candidates = []
        for tag, p, low, high in routed_context.bodies(sizing):
            if tag not in members:
                continue
            for room, (shape, floor, top, base) in areas.items():
                if low < top and high > floor and p.distance(shape) < gap:
                    candidates.append((base - high, room, tag, low - floor - free))
        if not candidates:
            raise ValueError("No revised ceiling covers " + unit)
        before, room, mark, _ = min(candidates)
        if before >= gap - 1e-7:
            continue
        # Least integral millimetre at the selected hydraulic sizes.
        shift = math.ceil((gap - before) * 1000 - 1e-7) / 1000
        if shift > budget + 1e-9:
            raise ValueError(
                f"{unit} needs {shift * 1000:g} mm lowering at {room} / {mark}, exceeding {budget * 1000:g} mm"
            )
        for _, key, tag, space in candidates:
            if shift > space + 1e-6:
                raise ValueError(
                    f"Lowering {unit} by {shift * 1000:g} mm violates {free:g} m free height at {key} / {tag}"
                )
        translate(current, nodes, circuits, shift)
        decisions[unit] = dict(
            room=room,
            mark=mark,
            before_m=before,
            required_m=gap,
            drop_m=shift,
            maximum_m=budget,
            after_m=before + shift,
            devices=sorted(nodes),
            ducts=sorted(ducts),
            circuits=sorted(circuits),
        )
    return current, decisions


def verify(old, plan, initial, observed, order):
    """Check realized displacements against the previous native issue and the change."""
    drops = {}
    decisions = plan.get("lowering", {})
    for unit, row in decisions.items():
        distance = row["drop_m"]
        if not (
            0 < distance <= order.get("max_drop_m", {}).get(unit, 0)
            and row["maximum_m"] == order["max_drop_m"][unit]
            and row["room"] in order["ceiling_reserves"]
        ):
            raise ValueError("Unauthorized lowering at " + unit)
        cap = plan["ceiling_reserves"][row["room"]]
        tag = row["mark"]
        upper = next(h for k, _, _, h in routed_context.bodies(plan) if k == tag)
        actual = cap["underside_m"] - upper
        if not (
            tag in cap["checked"]
            and abs(actual - row["after_m"]) < 1e-6
            and 0 <= actual - row["required_m"] + 1e-7 < 0.0010001
            and abs(row["before_m"] + distance - actual) < 1e-6
        ):
            raise ValueError("Recheck governing clearance after sizing at " + tag)
        for k in row["devices"]:
            a, b = initial["items"][k], observed["items"][k]
            target = [*a["xyz"][:2], a["xyz"][2] - distance]
            if (
                a.get("pinned") is not False
                or b.get("pinned") is not False
                or not (
                    math.dist(old["nodes"][k]["xyz"], a["xyz"]) <= 1e-5
                    and math.dist(plan["nodes"][k]["xyz"], target) <= 1e-5
                    and math.dist(b["xyz"], target) <= 1e-5
                )
            ):
                raise ValueError("Unexpected native elevation change at " + k)
            drops[k] = distance
        for m in row["ducts"]:
            if observed["items"][m].get("pinned") is not False:
                raise ValueError("Check pinned duct " + m)
            for end in ("start", "end"):
                a, b = old["ducts"][m][end], plan["ducts"][m][end]
                if math.dist([*a[:2], a[2] - distance], b) > 1e-6:
                    raise ValueError("Unexpected lowered duct face at " + m)
    return drops
