"""A physical connection graph for twin shafts and independent, equal-flow zone pairs."""

import math
from itertools import combinations
import shapely as sh
from bsa.field.routes import section
from . import duty, pressure

# Outside envelope dimensions, m. Air connections sit at face centres.
SIZES = {
    "AHU": [3.0, 3.0, 2.2],
    "hood": [1.16] * 3,
    "joint": [1.08] * 3,
    "terminal": [0.8] * 3,
}


def flow_data(q, d, b):
    return section(q, d, False, b)[:3]


def bore(q, role, b):
    for d in sorted(b["duct_mm"]):
        v, _, dp = flow_data(q, d, b)
        if (
            v <= b["velocity_ms"][role]
            and dp <= b["max_pa_m"]
            and (role != "runout" or d <= 710)
        ):
            return d
    raise ValueError(f"No {role} duct at {q} m3/h")


def graph(m, b, spec, *, select=False):
    p, n, h, L, W = duty.shell(m, b)
    sx = spec["shaft_x"]
    z = m["height_m"] + 1.65
    nodes = {}
    ducts = {}
    paths = {}

    def node(key, kind, xyz, floor):
        if key in nodes:
            raise ValueError("Duplicate station")
        nodes[key] = dict(kind=kind, xyz=xyz, size=SIZES[kind], floor=floor)
        return key

    def connect(code, a, c, role, system, q, reverse=False):
        if reverse:
            a, c = c, a
        u, v = nodes[a], nodes[c]
        (i,) = [
            j
            for j in range(3)
            if abs(v["xyz"][j] - u["xyz"][j]) > 1e-6
            and not (role == "shaft" and j == 1)
        ]
        delta = [0.0, 0.0, 0.0]
        delta[i] = 1 if v["xyz"][i] > u["xyz"][i] else -1

        def port(k, direction):
            # Two lower AHU collars are offset to the paired riser centre lines.
            xyz = nodes[k]["xyz"].copy()
            if k == "AHU" and i == 2:
                xyz[1] = 0.83 if system == "S" else -0.83
            xyz[i] += delta[i] * direction * nodes[k]["size"][i] / 2
            return [round(x, 7) for x in xyz]

        left, right = port(a, 1), port(c, -1)
        length = math.dist(left, right)
        if (right[i] - left[i]) * delta[i] < 0.14:
            raise ValueError("Short spool " + code)
        d = bore(q, role, b) if select else spec["mm"][code]
        vel, dyn, grad = flow_data(q, d, b)
        ducts[code] = dict(
            a=a,
            b=c,
            system=system,
            role=role,
            q=q,
            mm=d,
            start=left,
            end=right,
            m=length,
            velocity_ms=vel,
            gradient=grad,
            pa=length * grad + dyn * b["exit_k"],
        )
        return code

    node("AHU", "AHU", [sx, 0.0, z], n)
    total = sum(spec["flow"])
    for s, sign in (("S", 1), ("E", -1)):
        return_side = s == "E"
        weather = "OA" if s == "S" else "EA"
        node(weather, "hood", [sx - 4.0 * sign, 0.0, z], n)
        connect("D" + weather, weather, "AHU", "weather", weather, total, return_side)
        up = "AHU"
        stack = ["D" + weather]
        count = len(spec["stations"])
        for i in reversed(range(n)):
            deck = (i + 1) * h - 0.78
            level = str(i + 1)
            root = node(s + level, "joint", [sx, sign * 0.83, deck], i)
            tail = sum(spec["flow"][: (i + 1) * count])
            stack.append(connect("V" + root, up, root, "shaft", s, tail, return_side))
            up = root
            for side in (-1, 1):
                order = sorted(
                    [
                        j
                        for j, (x, _) in enumerate(spec["stations"])
                        if side * (x - sx) > 0
                    ],
                    key=lambda j: abs(spec["stations"][j][0] - sx),
                )
                trunk = stack.copy()
                prev = root
                for r, j in enumerate(order):
                    x, y = spec["stations"][j]
                    key = s + level + str(j + 1)
                    tap = node("J" + key, "joint", [x, 0.83 * sign, deck], i)
                    term = node(key, "terminal", [x, y * sign, deck], i)
                    q = spec["flow"][i * count + j]
                    through = sum(spec["flow"][i * count + k] for k in order[r:])
                    trunk.append(
                        connect("M" + key, prev, tap, "main", s, through, return_side)
                    )
                    paths[key] = trunk + [
                        connect("B" + key, tap, term, "runout", s, q, return_side)
                    ]
                    prev = tap
    if not select and set(spec["mm"]) != set(ducts):
        raise ValueError("Duct inventory mismatch")
    return nodes, ducts, paths


def validate(m, b, spec, zones):
    p, n, h, L, W = duty.shell(m, b)
    x = spec["shaft_x"]
    count = len(zones) // n
    if (
        not math.isfinite(x)
        or len(spec["stations"]) != count
        or spec["flow"] != [r["q"] for r in zones]
        or not all(0 < q < 100000 for q in spec["flow"])
    ):
        raise ValueError("Flow or zone count differs from required design duties")
    if (
        not p.covers(sh.box(x - 4.65, -2.9, x + 4.65, 2.9))
        or b["weather_spacing_m"] > 8
    ):
        raise ValueError("No clear roof plant and separated weather route")
    if (
        b["access_m"] > min(3, 2.8) - 1.5 - b["wall_m"] / 2
        or b["slab_m"] > 0.22
        or b["shaft_gap_m"] > 0.18
    ):
        raise ValueError("Plant service envelope or penetration requires revision")
    if h - 0.78 - 0.54 < b["min_clear_m"] - 1e-6:
        raise ValueError("Insufficient occupied clearance")
    for j, (tx, ty) in enumerate(spec["stations"]):
        a = L * (j / count - 0.5)
        c = a + L / count
        if not (
            a + 0.55 <= tx <= c - 0.55
            and 2.05 <= ty <= W / 2 - 0.5
            and abs(tx - x) >= 1.24
        ):
            raise ValueError("Invalid station or shaft setback")
        for side in (1, -1):
            half = p.intersection(
                sh.box(
                    a if j else p.bounds[0],
                    0 if side == 1 else -W,
                    c if j + 1 < count else p.bounds[2],
                    W if side == 1 else 0,
                )
            )
            if (
                max(math.dist(pt, (tx, ty * side)) for pt in sh.get_coordinates(half))
                > b["terminal_distance_m"]
            ):
                raise ValueError("Terminal reach requires further division")
    if not spec["stations"][count // 2 - 1][0] < x < spec["stations"][count // 2][0]:
        raise ValueError("Shaft must serve both sides")
    if "mm" in spec and any(d not in b["duct_mm"] for d in spec["mm"].values()):
        raise ValueError("Invalid diameter")


def evaluate(m, b, spec, zones, *, select=False):
    validate(m, b, spec, zones)
    nodes, ducts, paths = graph(m, b, spec, select=select)
    revision = {}
    if select:
        ducts, history = pressure.revise(ducts, paths, b)
        revision["pressure_revision"] = history
    p = sh.Polygon(m["outline"])
    shapes = {}
    for key, u in nodes.items():
        x, y, z = u["xyz"]
        a, c, f = u["size"]
        shapes[key] = sh.box(x - a / 2, y - c / 2, x + a / 2, y + c / 2)
        if not p.covers(shapes[key].buffer(0.06)):
            raise ValueError("Box outside shell")
    for i, j in combinations(nodes, 2):
        if (
            nodes[i]["floor"] == nodes[j]["floor"]
            and shapes[i].distance(shapes[j]) < 0.09
        ):
            raise ValueError("Overlapping boxes")
    for k, d in ducts.items():
        if (
            d["mm"] > 1000
            or d["role"] == "runout"
            and d["mm"] > 710
            or d["gradient"] > b["max_pa_m"]
            or d["velocity_ms"] > b["velocity_ms"][d["role"]]
        ):
            raise ValueError("Duct outside bounds " + k)
        line = (
            sh.LineString([d["start"][:2], d["end"][:2]])
            if d["role"] != "shaft"
            else sh.Point(d["start"][:2])
        )
        envelope = line.buffer(d["mm"] / 2000 + 0.03)
        if not p.covers(envelope):
            raise ValueError("Duct outside shell " + k)
        if d["role"] != "shaft":
            for key, u in nodes.items():
                if (
                    key not in (d["a"], d["b"])
                    and u["floor"] == nodes[d["a"]]["floor"]
                    and shapes[key].intersects(envelope)
                ):
                    raise ValueError("Duct interference " + key)
    summary = metrics(b, ducts, paths)
    return dict(nodes=nodes, ducts=ducts, paths=paths, **summary, **revision)


def metrics(b, ducts, paths):
    sides = pressure.circuits(ducts, paths, b)
    available = {s: pressure.limit(b, s, v["q_m3h"]) for s, v in sides.items()}
    if any(v["required_pa"] > available[s] + 1e-8 for s, v in sides.items()):
        raise ValueError("Excessive fan duty")

    def combined(name):
        return {**sides["S"][name], **sides["E"][name]}

    return dict(
        critical=[sides[s]["critical"] for s in "SE"],
        path_pa=combined("path_pa"),
        balance_pa=combined("balance_pa"),
        balance_zeta=combined("balance_zeta"),
        limits_pa=available,
        damper_settings_verified=False,
        length_m=sum(d["m"] for d in ducts.values()),
        surface_m2=sum(math.pi * d["mm"] / 1000 * d["m"] for d in ducts.values()),
        plant=duty.plant(ducts["DOA"]["q"], b, [sides[s]["required_pa"] for s in "SE"]),
    )
