"""Check cabinet service access, available clearance and duty on the placed air system."""

import math

import shapely as sh

from . import room_outlets, room_thermal, room_trees, route_geometry


def check(
    spec, room, plan, unit, unit_mark, members, scene, demand, *, side=None, panels=None
):
    """Use the same service and duty tests on the first layout and later edits."""
    gap = spec["clearance"]["clearance_m"]
    rows = route_geometry.parts(plan, gap)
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
    if route_geometry.obstacles(plan, scene, parts, spec["clearance"]):
        raise ValueError("Local layout would cut a wall")
    u = plan["nodes"][unit_mark]
    z = u["xyz"][2]
    h = u["size"][2]
    blocked = [p for k, p, _, _ in parts if k != unit_mark]
    clear = []
    for sign in [side] if side is not None else unit.get("access_sides", (1, -1)):
        try:
            candidate = route_geometry.access(u, unit, usable, blocked, gap, side=sign)
            route_geometry.obstacles(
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
