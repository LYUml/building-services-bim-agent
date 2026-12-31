"""Physical two-way air services for a bank of rooms on one level."""

import math
from bsa.field import spaces
from bsa.split_system import terminal_catalogue as terminals
from . import network, pressure, wenta, duty, mixing, bank_filter
from .bank_branches import PANELS


def topology(tag, rooms, sign, rows, air, unit):
    start, first = rooms[0], spaces.polygon(rooms[0])
    x, y, u, v = first.bounds
    edge = x if sign == 1 else u
    mid = (y + v) / 2
    z = start["z"] + start["h"] - 0.25
    nodes = {}
    ducts = {}
    family = "AH" + tag
    air_balance = mixing.duty(rows, air, unit) if "return_air" in air else None

    def place(key, kind, xyz, size, selection, **extra):
        if key in nodes:
            raise ValueError("Duplicate air node " + key)
        nodes[key] = dict(
            floor=0,
            angle=0.0,
            xyz=xyz,
            size=size,
            kind=kind,
            selection=selection,
            **extra,
        )
        return key

    dx, dy, dz = unit["cabinet_m"]
    mount = round(edge - sign * (air["outside_setback_m"] + dx / 2), 6)
    place(family, "AHU", [mount, mid, z + 0.3 - dz / 2], [dx, dy, dz], unit["id"])
    end_losses = {}
    roles = {}
    for side in ("S", "E"):
        service = "OA" if side == "S" else "EA"
        ordinate = round(y + 0.52 if side == "S" else v - 0.52, 6)
        if abs(ordinate - mid) + 0.23 > dy / 2:
            raise ValueError("Cabinet connection spacing")

        def link(key, a, c, kind, code, q, mm=None):
            pa, pb = nodes[a], nodes[c]
            axis = 1 if kind == "runout" else 0
            sense = math.copysign(1, pb["xyz"][axis] - pa["xyz"][axis])
            left, right = pa["xyz"].copy(), pb["xyz"].copy()
            left[axis] += sense * pa["size"][axis] / 2
            right[axis] -= sense * pb["size"][axis] / 2
            if kind != "runout":
                left[1] = right[1] = ordinate
            left[2] = right[2] = z
            left = [round(t, 6) for t in left]
            right = [round(t, 6) for t in right]
            if (right[axis] - left[axis]) * sense < 0.14 or any(
                left[i] != right[i] for i in range(3) if i != axis
            ):
                raise ValueError("Spool length " + key)
            if side == "E":
                a, c, left, right = c, a, right, left
            if mm is None:
                mm = network.bore(q, kind, air)
            stub = dict(
                a=a,
                b=c,
                role=kind,
                system=code,
                circuit=code + tag,
                q=q,
                start=left,
                end=right,
                m=math.dist(left, right),
            )
            ducts[key] = pressure.resized(stub, mm, air)

        branches = []
        for room in rooms:
            row = rows[room["key"]]
            t = row["terminal"]
            if abs(z - (room["z"] + room["h"] - 0.25)) > 0.0001:
                raise ValueError("Irregular soffits")
            for i, (sx, sy) in enumerate(row["supply" if side == "S" else "extract"]):
                key = side + room["key"][1:] + chr(65 + i)
                name = t["model"] if side == "S" else "Extract"
                info = {}
                if side == "S":
                    info["diffuser"] = terminals.plenum(
                        PANELS[name]["inches"], t["mm"], terminals.BOX_M, name
                    )
                # Use the symbol X axis for the inlet plate and the survey Y axis for the branch.
                place(
                    key,
                    "terminal",
                    [sx, sy, z],
                    list(terminals.BOX_M),
                    name,
                    label=[sx - 0.89, sy + 0.68, z],
                    **info,
                )
                nodes[key]["angle"] = math.pi / 2
                joint = place("J" + key, "joint", [sx, ordinate, z], [0.46] * 3, "Tap")
                end_losses[key] = t["face_pa"] if side == "S" else air["return_pa"]
                roles[key] = room["key"]
                q = round(t["flow_lps"] * 3.6, 6)
                link("B" + key, joint, key, "runout", side, q, t["mm"])
                branches.append((sx, joint, key, q))
        branches.sort(reverse=sign < 0)
        flow = math.fsum(r[-1] for r in branches)
        hood = place(
            service + tag,
            "hood",
            [mount - sign * (dx / 2 + air["hood_offset_m"]), ordinate, z],
            [0.62] * 3,
            service,
        )
        link(
            "D" + hood,
            hood,
            family,
            "weather",
            service,
            air_balance["outdoor_m3h"] if air_balance else flow,
        )
        previous = family
        for _, joint, key, q in branches:
            link("M" + key, previous, joint, "main", side, round(flow, 6))
            previous = joint
            flow -= q
    if (
        math.dist(nodes["OA" + tag]["xyz"], nodes["EA" + tag]["xyz"])
        < air["minimum_weather_spacing_m"]
    ):
        raise ValueError("Weather separation")
    net = dict(tag=tag, nodes=nodes, ducts=ducts, end_losses=end_losses, roles=roles)
    if air_balance:
        net["air_balance"] = air_balance
        mixing.confirm(net, rows)
    return net


def solve(net, air, side):
    supply = side == "S"
    root = "OA" if supply else "EA"
    tag = net["tag"]
    group = {
        k: d
        for k, d in net["ducts"].items()
        if d["circuit"] in (side + tag, root + tag)
    }
    links = {
        k: (d["a"], d["b"]) if supply else (d["b"], d["a"]) for k, d in group.items()
    }
    loss = {k: v for k, v in net["end_losses"].items() if k.startswith(side)}
    extra = 0
    weather = "D" + root + tag
    if "air_balance" in net:
        if links.pop(weather) != (root + tag, "AH" + tag):
            raise ValueError("Missing weather connection " + tag)
        leg = group.pop(weather)
        if abs(leg["q"] - net["air_balance"]["outdoor_m3h"]) > 0.05:
            raise ValueError("Weather duct flow " + weather)
        extra = leg["pa"]
    result = wenta.solve(
        ("AH" if "air_balance" in net else root) + tag,
        links,
        {k: group["B" + k]["q"] for k in loss},
        group,
        fixed_pa=air["unit_pa"][int(not supply)] + extra,
        terminal_pa=loss,
        rho=air["rho"],
    )
    if "air_balance" in net:
        if abs(result["q_m3h"] - net["air_balance"]["return_m3h"]) > 0.1:
            raise ValueError("Mixed-air return imbalance " + tag)
        result["duct_m3h"][weather] = leg["q"]
        result["root"] = root + tag
        for path in result["paths"].values():
            path.insert(0, weather)
    return result


def bore_options(ducts, air, main_limit):
    """Offer the same discrete sizes for required and optional pressure relief."""
    offers = {}
    for k, d in ducts.items():
        offers[k] = []
        if d["role"] == "runout":
            continue
        limit = main_limit if d["role"] == "main" else 400
        for mm in sorted(set(air["duct_mm"])):
            if d["mm"] < mm <= limit:
                relief = d["pa"] - pressure.resized(d, mm, air)["pa"]
                if relief > 0:
                    offers[k].append(
                        (relief, math.pi * d["m"] * (mm - d["mm"]) / 1000, mm)
                    )
    return offers


def larger_bores(ducts, air, paths, loads, *, main_limit=400):
    """Minimum extra barrel area to relieve the given terminal deficits."""
    offers = bore_options(ducts, air, main_limit)
    changes = []
    for k, mm in pressure.minimum_surface(paths, loads, offers).items():
        changes.append(dict(duct=k, before_mm=ducts[k]["mm"], after_mm=mm))
        ducts[k] = pressure.resized(ducts[k], mm, air)
    return changes


def performance(net, air, unit, temp, heat, *, select=False):
    initial = {}
    config = dict(air, fan_curves=unit["fan_curves"])
    filter_pa = bank_filter.loading(config)
    changes = []
    paths = {}
    loads = {}
    ceiling = {}
    for side in "SE":
        t = solve(net, air, side)
        cap = pressure.limit(config, side, t["q_m3h"])
        ceiling[side] = cap
        # Preserve the separate project reserve at the harder duty as well.
        cap -= filter_pa[side]
        initial[side] = t["required_pa"]
        paths.update(t["paths"])
        loads.update({k: v - cap for k, v in t["path_pa"].items() if v > cap + 1e-7})
    ducts = net["ducts"]
    if loads and select:
        changes = larger_bores(ducts, air, paths, loads)
    for k, d in ducts.items():
        if (
            d["mm"] > 400.001
            or d["velocity_ms"] > air["velocity_ms"][d["role"]] + 1e-4
            or d["gradient"] > air["max_pa_m"] + 1e-4
        ):
            raise ValueError("Duct clearance or velocity " + k)
    sides = {s: solve(net, air, s) for s in "SE"}
    if sum(len(r["duct_m3h"]) for r in sides.values()) != len(ducts):
        raise ValueError("Duct inventory")
    q = sides["S"]["q_m3h"]
    if abs(q - sides["E"]["q_m3h"]) > 0.1 or q > unit["limits_m3h"] + 1e-6:
        raise ValueError("Volume range")
    static = [v["required_pa"] for v in sides.values()]
    if any(v["required_pa"] > ceiling[k] + 1e-7 for k, v in sides.items()):
        raise ValueError("Fan budget " + net["tag"])

    def rate(pressures):
        plant = duty.plant(
            q,
            dict(air, ua_w_k=unit["ua_w_k"], supply_c=temp, heat_supply_c=heat),
            pressures,
            outdoor_m3h=net.get("air_balance", {}).get("outdoor_m3h"),
        )
        if (
            plant["cooling_coil_kw"] > unit["cooling_kw"]
            or plant["frost_bypass_heat_kw"] > unit["heat_kw"]
        ):
            raise ValueError("Coil capacity")
        if "heat_rejection" in air and (
            not unit.get("resistance_reheat_kw")
            or plant["reheat_kw"] > unit["resistance_reheat_kw"]
        ):
            raise ValueError("Independent DX reheat capacity")
        return plant

    plant = rate(static)
    loaded = {}
    if "filter_loading" in air:
        loaded["loaded"] = bank_filter.verify(
            net, config, sides, ceiling, initial, plant, solve, rate
        )
    return dict(
        sides=sides,
        limits_pa=ceiling,
        initial_pa=initial,
        changes=changes,
        plant=plant,
        **loaded,
        surface_m2=sum(math.pi * d["m"] * d["mm"] / 1000 for d in ducts.values()),
        length_m=sum(d["m"] for d in ducts.values()),
    )
