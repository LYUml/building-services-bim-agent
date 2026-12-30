"""Compile directed round ducts into the same service graph used for Revit issue."""

from collections import defaultdict
from copy import deepcopy
import math
import re

from . import air_tables, interference, service_topology, pressure, wenta


def fields(row, required, optional=""):
    if (
        not isinstance(row, dict)
        or set(required.split()) - row.keys()
        or row.keys() - set((required + " " + optional).split())
    ):
        raise ValueError("Expected fields " + required + " with optional " + optional)


def identity(key):
    if not isinstance(key, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,47}", key
    ):
        raise ValueError("Use short, unambiguous component marks")
    return key.casefold()


def vector(p, size=False):
    if (
        not isinstance(p, list)
        or len(p) != 3
        or any(
            type(v) not in (int, float) or not math.isfinite(v) or (size and v <= 0.024)
            for v in p
        )
    ):
        raise ValueError(
            "Expected three coordinates or positive device dimensions in metres"
        )
    return p


def end_loss(tag, node):
    """Interpolate the project end loss only inside the evidenced duty range."""
    record = node["loss_curve"]
    fields(record, "source basis points")
    curve = record["points"]
    if (
        record["basis"] not in ("assumption", "catalogue", "brief")
        or not isinstance(record["source"], str)
        or not record["source"].strip()
        or not isinstance(curve, list)
        or any(not isinstance(p, list) or len(p) != 2 for p in curve)
    ):
        raise ValueError("Expected terminal [m3/h, Pa] points and source at " + tag)
    value = wenta.interpolate(curve, node["duty_m3h"])
    if value is None or any(a[1] > b[1] for a, b in zip(curve, curve[1:])):
        raise ValueError("End loss outside supported rising curve at " + tag)
    return value


def validate_nodes(nodes):
    for tag, n in nodes.items():
        typ = n.get("kind")
        if typ not in ("terminal", "AHU", "joint", "heater", "hood"):
            raise ValueError("Unknown service role at " + tag)
        required = "kind xyz size floor selection"
        if typ in ("terminal", "hood"):
            required += " duty_m3h loss_pa"
            wenta.number(n.get("loss_pa"), tag + " end loss")
        if typ == "terminal":
            required += " room label"
            vector(n.get("label"))
        fields(n, required, "angle loss_curve" if typ == "terminal" else "angle")
        if "loss_curve" in n and abs(n["loss_pa"] - end_loss(tag, n)) > 1e-6:
            raise ValueError("Scheduled end loss differs from curve at " + tag)
        vector(n["xyz"])
        vector(n["size"], True)
        angle = n.get("angle", 0)
        if type(angle) not in (int, float) or not math.isfinite(angle):
            raise ValueError("Expected a horizontal device rotation in radians")
        if not (
            isinstance(n["selection"], str)
            and n["selection"].isprintable()
            and n["selection"].strip()
            and len(n["selection"]) <= 160
        ):
            raise ValueError("Missing device or fitting description at " + tag)


def face(n, point, normal):
    c, s = math.cos(n["angle"]), math.sin(n["angle"])

    def local(v):
        x, y, z = v
        return [c * x + s * y, -s * x + c * y, z]

    axis = local(normal)
    i = max(range(3), key=lambda j: abs(axis[j]))
    if abs(abs(axis[i]) - 1) > 1e-10:
        raise ValueError("Duct axis must be normal to the cabinet face")
    loc = local([a - b for a, b in zip(point, n["xyz"], strict=True)])
    if abs(loc[i] - axis[i] * n["size"][i] / 2) > 0.000001:
        raise ValueError("Duct endpoint misses the designated face")
    return min(n["size"][j] - 2 * abs(loc[j]) for j in range(3) if j != i) * 1000


def options(code, link, nodes, q, b):
    fields(link, "a b k", "start end sizes_mm")
    a, b_tag = link["a"], link["b"]
    first, last = nodes[a], nodes[b_tag]
    explicit = "start" in link or "end" in link
    if explicit:
        u, v = vector(link.get("start")), vector(link.get("end"))
    else:
        u, v = first["xyz"], last["xyz"]
    length = math.dist(u, v)
    if not length > 0:
        raise ValueError("Zero length route " + code)
    direction = [(y - x) / length for x, y in zip(u, v)]
    if not explicit:

        def centre(n, sign):
            c, s = math.cos(n["angle"]), math.sin(n["angle"])
            x, y, z = direction
            j = max(range(3), key=lambda i: abs((c * x + s * y, -s * x + c * y, z)[i]))
            return [
                x + sign * d * n["size"][j] / 2 for x, d in zip(n["xyz"], direction)
            ]

        u, v = centre(first, 1), centre(last, -1)
    m = math.dist(u, v)
    if sum((y - x) * d for x, y, d in zip(u, v, direction)) < 0.00254:
        raise ValueError("Overlapping equipment or short duct " + code)
    cap = min(face(first, u, direction), face(last, v, [-x for x in direction]))
    coeff = wenta.number(link["k"], code + " loss coefficient")
    sizes = link.get("sizes_mm", b["sizes_mm"])
    choices = {}
    if not isinstance(sizes, list):
        raise ValueError("Expected sizes_mm array")
    for mm in sorted(
        {wenta.number(v, code + " diameter", positive=True) for v in sizes}
    ):
        if mm + 20 > cap + 1e-6:
            continue
        trial = pressure.resized(
            dict(a=a, b=b_tag, start=u, end=v, m=m, q=q), mm, dict(b, exit_k=coeff)
        )
        if (
            trial["velocity_ms"] <= b["max_velocity_ms"]
            and trial["gradient"] <= b["max_pa_m"]
        ):
            choices[mm] = trial
    if not choices:
        raise ValueError(
            "No permitted diameter fits the collars and hydraulic limits at " + code
        )
    return choices


def circuit(code, request, nodes, limits, fan_data=None, *, selected=None):
    fields(request, "unit system fixed_pa available_pa ducts", "reserve_pa")
    system, root, links = request["system"], request["unit"], request["ducts"]
    if system not in service_topology.AIR_TYPES or nodes[root]["kind"] != "AHU":
        raise ValueError("Unknown circuit or equipment at " + code)
    if not isinstance(links, dict) or not links:
        raise ValueError("No ducts at " + code)
    # An extract, return or intake has physical directions towards the unit.
    order = ("b", "a") if system in ("E", "X", "OA") else ("a", "b")
    arcs = {k: (r[order[0]], r[order[1]]) for k, r in links.items()}
    members = {m for pair in arcs.values() for m in pair}
    leaf_kind = "hood" if system in ("OA", "EA") else "terminal"
    if any(
        nodes[k]["kind"] not in (leaf_kind, "joint", "heater") for k in members - {root}
    ):
        raise ValueError("Circuit must serve its own terminals or weather openings")
    ends = {
        k: nodes[k]["duty_m3h"]
        for k in sorted(members)
        if nodes[k]["kind"] == leaf_kind
    }
    _, _, flow = wenta.propagate(root, arcs, ends)
    choices = {k: options(k, link, nodes, flow[k], limits) for k, link in links.items()}
    runs = {k: next(iter(v.values())) for k, v in choices.items()}

    def solve():
        return wenta.solve(
            root,
            arcs,
            ends,
            runs,
            fixed_pa=request["fixed_pa"],
            terminal_pa={k: nodes[k]["loss_pa"] for k in ends},
            rho=limits["rho"],
        )

    initial = solve()
    available = wenta.number(
        request["available_pa"], code + " pressure allowance", positive=True
    )
    reserve = wenta.number(request.get("reserve_pa", 0), code + " protected reserve")
    limit = available - reserve
    if limit <= 0:
        raise ValueError("Pressure reserve exhausts the allowance on " + code)
    deficits = {k: v - limit for k, v in initial["path_pa"].items() if v > limit + 1e-8}
    edits = {}
    if selected is None and (deficits or fan_data is not None):
        offers = {
            k: [
                (r["pa"] - alt["pa"], math.pi * r["m"] * (mm - r["mm"]) / 1000, mm)
                for mm, alt in choices[k].items()
                if alt["pa"] < r["pa"]
            ]
            for k, r in runs.items()
        }
        if fan_data is not None:
            fan_data[code] = pressure.surface_frontier(
                initial["paths"], initial["path_pa"], offers
            )
        if deficits:
            selected = pressure.minimum_surface(initial["paths"], deficits, offers)
    for k, mm in (selected or {}).items():
        edits[k] = dict(before_mm=runs[k]["mm"], after_mm=mm)
        runs[k] = choices[k][mm]
    final = solve()
    if final["required_pa"] > limit + 1e-8:
        raise ValueError("Unresolved pressure deficit " + code)
    for r in runs.values():
        r.update(circuit=code, system=system)
    return (
        runs,
        dict(
            initial=initial,
            final=final,
            available_pa=available,
            changes=edits,
            **(dict(reserve_pa=reserve) if "reserve_pa" in request else {}),
        ),
        members,
    )


def size_network(source, excluded=()):
    """Size the hydraulic tree. Geometry approval is required before use."""
    source = deepcopy(source)
    if excluded:
        for request in source["circuits"].values():
            for mark, line in request["ducts"].items():
                if mark in excluded:
                    line["sizes_mm"] = [
                        d
                        for d in line.get("sizes_mm", source["limits"]["sizes_mm"])
                        if d < excluded[mark]
                    ]
    b = source["limits"]
    fields(b, "rho roughness_mm kinematic_viscosity sizes_mm max_velocity_ms max_pa_m")
    for field in b.keys() - {"sizes_mm"}:
        wenta.number(b[field], field, positive=field != "roughness_mm")
    if not isinstance(b["sizes_mm"], list) or not b["sizes_mm"]:
        raise ValueError("Provide permitted round diameters")
    for mm in b["sizes_mm"]:
        wenta.number(mm, "diameter", positive=True)
    nodes = source["nodes"]
    validate_nodes(nodes)
    devices = {k: dict(n, angle=n.get("angle", 0.0)) for k, n in nodes.items()}
    tags = {identity(k) for k in devices}
    if len(tags) != len(nodes) or not source["circuits"]:
        raise ValueError("Repeated device marks or missing circuits")
    ducts = {}
    studies = {}
    owners = defaultdict(list)
    duties = defaultdict(dict)
    frontiers = {} if "fans" in source else None
    for key, cfg in source["circuits"].items():
        if identity(key) in {k.casefold() for k in studies}:
            raise ValueError("Duplicate circuit " + key)
        runs, proof, members = circuit(key, cfg, devices, b, frontiers)
        studies[key] = proof
        for k in members:
            owners[k].append(key)
        for k, d in runs.items():
            if identity(k) in tags:
                raise ValueError("Repeated mark " + k)
            tags.add(k.casefold())
            ducts[k] = d
        unit = duties[cfg["unit"]]
        if cfg["system"] in unit:
            raise ValueError("One tree per equipment service required")
        unit[cfg["system"]] = proof["final"]["q_m3h"]
    for k, v in devices.items():
        if not owners[k] or len(owners[k]) > 1 and v["kind"] != "AHU":
            raise ValueError("Missing or shared circuit at " + k)
    for k, u in duties.items():
        if (
            abs(
                u.get("S", 0)
                + u.get("EA", 0)
                - u.get("E", 0)
                - u.get("X", 0)
                - u.get("OA", 0)
            )
            > 0.01
        ):
            raise ValueError("Unbalanced air at " + k)
        if (
            u.get("OA", 0) > u.get("S", 0) + 0.01
            or u.get("X", 0) > u.get("EA", 0) + 0.01
        ):
            raise ValueError("Check outdoor and exhaust air at " + k)
    plan = dict(
        nodes=devices,
        ducts=ducts,
        pressure=studies,
        unit_m3h=dict(duties),
        label_terminals=True,
    )
    if frontiers is not None:
        from . import routed_fans

        routed_fans.apply(source, plan, frontiers)
    if not air_tables.terminal_branches(plan):
        raise ValueError("Missing room terminals")
    service_topology.intended(devices, ducts)
    return plan


def compile_network(source):
    from . import routed_response

    plan = size_network(source)
    interference.planned(plan["ducts"], {})
    return routed_response.evaluate(source, plan)
