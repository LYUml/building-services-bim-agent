"""Compile editable refrigerant lines and a gravity drain ending at a proposed air break."""

import math
import shapely as sh
from bsa.roomair.architecture import loops
from .geometry import at
from .sleeve_envelope import reservation, sleeve
from . import transit
from .performance import DATA, refrigerant, drainage, air


def installation(room, row, slot, depth, sense, b):
    j = row["key"][1:]
    cfg = b["split"]
    prod = DATA["devices"][row["indoor"]]
    if prod["outdoor"] != row["outdoor"]:
        raise ValueError("Incorrect outdoor unit")
    a = slot["anchor"]
    axis = slot["along"]
    # The supply axis is local +X. A side face points outwards on either handed unit.
    yaw = math.atan2(axis[1] * sense, axis[0] * sense)
    walls = slot.get("setback_m", cfg["back_from_inner_face_m"])
    drain = cfg["air_break_m"]
    top = room["h"] + room["z"]
    center = top - 0.22
    edge = max(
        0.45, next(d[7] for d in b["devices"] if d[0] == row["indoor"]) / 2000 + 0.075
    )
    w, d, h = [x * 0.001 for x in prod["size_mm"]]
    coil_z = top - cfg["condenser_drop_m"]
    near = -depth + edge
    fall = (drain - near) * cfg["drain_grade"]
    receiver_z = center - 0.07 - fall
    receiving = at(a, axis, drain + 0.065, 0.15)
    outdoor = at(a, axis, walls + d / 2)
    label = "O" + j
    receiver = "T" + j
    units = {
        label: dict(
            kind="outdoor",
            size=[w, d, h],
            angle=yaw,
            xyz=outdoor + [coil_z],
            selection=row["outdoor"],
            floor=room["index"],
            pipe_ports=[],
        ),
        receiver: dict(
            kind="airbreak",
            size=[0.105, 0.13, 0.16],
            angle=yaw,
            xyz=receiving + [receiver_z],
            selection="Proposed condensate air break",
            floor=room["index"],
            pipe_ports=[],
        ),
    }
    pipes = {}
    branches = []
    for service, x, z, od, target, run, grade in [
        ("L", -0.15, 0.045, prod["liquid_mm"], label, walls, 0),
        ("G", -0.015, 0.045, prod["gas_mm"], label, walls, 0),
        ("C", 0.15, -0.07, 26.0, receiver, drain, cfg["drain_grade"]),
    ]:
        size = 20 if service == "C" else od
        delta = fall if service == "C" else 0.0
        port0 = [-sense, -grade]
        port1 = [sense, grade]
        start = at(a, axis, near, x) + [center + z]
        end = at(a, axis, run, x) + [center + z - delta]
        branches.append([service, [sense * x, -sense * edge, z], port0, size])
        node = units[target]
        node["pipe_ports"].append(
            [
                service,
                [
                    0.0 if service == "C" else sense * x,
                    sense * node["size"][1] / 2,
                    end[2] - node["xyz"][2],
                ],
                port1,
                size,
            ]
        )
        pipes[service + j] = dict(
            a="U" + j,
            b=target,
            floor=room["index"],
            start=start,
            end=end,
            nominal_mm=size,
            od_mm=od,
            service=service,
        )
    reserve = reservation(dict(slot, setback_m=walls), [w, d, h], cfg)
    return dict(
        units=units,
        pipes=pipes,
        ports=branches,
        reservation=list(map(list, reserve.exterior.coords)),
        wall=slot,
    )


def cut_clearances(level, proposals):
    # Rebuild only the new reference solids. Preserve surveyed walls and original room rings.
    output = []
    for piece in level["objects"]["WALL"]:
        low = piece["z"]
        high = low + piece["h"]
        face = sh.Polygon(piece["rings"][0], piece["rings"][1:])
        cuts = [
            (z, end, p)
            for z, end, p in proposals
            if z < high and end > low and p.intersects(face)
        ]
        if not cuts:
            output.append(piece)
            continue
        levels = sorted(
            {
                low,
                high,
                *[
                    t
                    for z, end, _ in cuts
                    for t in (z, end)
                    if low + 0.002 < t < high - 0.002
                ],
            }
        )
        for start, stop in zip(levels, levels[1:]):
            rem = face.difference(
                sh.union_all(
                    [p for z, end, p in cuts if z <= (start + stop) * 0.5 < end]
                )
            )
            for shape in sh.get_parts(rem):
                if shape.geom_type == "Polygon" and shape.area > 0.0005:
                    output.append(dict(z=start, h=stop - start, rings=loops(shape)))
    level["objects"]["WALL"] = output


def compile_job(a, rooms, rows, routes, b):
    clearances = [[] for _ in a["levels"]]
    equipment = {}
    pipes = {}
    for r, t in zip(rooms, rows, strict=True):
        name = "U" + r["key"][1:]
        route = routes[r["key"]]
        segments = installation(r, t, route["slot"], route["depth"], route["sense"], b)
        slot = segments["wall"]
        center = r["z"] + r["h"] - 0.22
        low = min(t["end"][2] for t in segments["pipes"].values()) - 0.06
        if low < r["z"] + b["limits"]["free_m"]:
            raise ValueError("Sleeve below project void")
        if "transit" in slot:
            cfg = b["split"]
            low -= cfg.get("setout_tolerance_m", 0) * cfg["drain_grade"]
            if low < r["z"] + b["limits"]["free_m"]:
                raise ValueError("Internal opening below project void")
            i = r["index"]
            transit.register(
                a["levels"][i], clearances[i], slot, low, center + 0.105, r["key"]
            )
        clearances[r["index"]].append(
            (
                low,
                center + 0.105,
                sleeve(slot),
            )
        )
        equipment.update(segments["units"])
        pipes.update(segments["pipes"])
        a["nodes"][name]["pipe_ports"] = segments["ports"]
        a.setdefault("service_routes", {})[r["key"]] = route
    for level, cuts in zip(a["levels"], clearances, strict=True):
        cut_clearances(level, cuts)
    a["services"] = dict(equipment=equipment, pipes=pipes)


def check_room(t, prod, n, des, b):
    j = t["key"][1:]
    liquid = n["L" + j]
    gas = n["G" + j]
    drain = n["C" + j]
    ref = refrigerant(
        prod, liquid["m"], gas["m"], n["O" + j]["xyz"][2] - n["U" + j]["xyz"][2]
    )
    xy = math.dist(drain["start"][:2], drain["end"][:2])
    cd = drainage(xy, drain["start"][2] - drain["end"][2], t["latent_w"], b)
    fan = air(
        des,
        math.dist(t["coords"][:2], t["coords"][2:]),
        b,
        model=t.get("terminal", "TMRA"),
        include_low=True,
    )
    return dict(refrigerant=ref, condensate=cd, air=fan)
