"""Straight independent ventilation runs through verified external wall sections."""

from collections import Counter
import math

import shapely as sh

from . import bank_exhaust, pressure, service_clearance


def candidates(room, wall, scene, spec, air, mm, *, refine=False):
    """Sample clear wall bands. On retry include locations near both jambs."""
    x, y, u, v = wall["p"].bounds
    axis = 0 if u - x < v - y else 1
    cross = 1 - axis
    start, stop = (x, y)[axis], (u, v)[axis]
    base = room["p"].bounds
    if abs(base[axis] - stop) < 0.001:
        sign = -1
        face = stop
    elif abs(base[axis + 2] - start) < 0.001:
        sign = 1
        face = start
    else:
        return
    half = mm / 2000 + air["opening_margin_m"]
    level = room["z"] + spec["centre_m"]
    if (
        level - half <= wall["z"]
        or level + half + air["opening_head_m"] > wall["z"] + wall["h"] + 1e-7
    ):
        return
    lo = max(base[cross], (x, y)[cross])
    hi = min(base[cross + 2], (u, v)[cross])
    pad = half + air["clearance_m"]
    bands = [(lo + pad, hi - pad)]
    for ob in scene:
        if (
            ob["category"] == "area"
            or ob["guid"] == wall["guid"]
            or ob["p"].distance(wall["p"]) > air["clearance_m"]
        ):
            continue
        if (
            max(level - half, ob["z"])
            >= min(level + half, ob["z"] + ob["h"]) + air["clearance_m"]
        ):
            continue
        bbox = ob["p"].bounds
        a, c = bbox[cross] - pad, bbox[cross + 2] + pad
        bands = [
            seg
            for low, high in bands
            for seg in ((low, min(high, a)), (max(low, c), high))
            if seg[1] > seg[0] + 0.001
        ]
    for low, high in sorted(bands, key=lambda r: (r[0] - r[1], r[0])):
        if low >= high:
            continue
        fractions = (0.5, 0.25, 0.75)
        if refine:
            fractions += (0.125, 0.875, 0.025, 0.975, 0.375, 0.625)
        for along in dict.fromkeys(round(low + (high - low) * f, 6) for f in fractions):
            midpoint = (start + stop) / 2
            points = [
                (d, t) if axis == 0 else (t, d)
                for d in (start, stop)
                for t in (along - half, along + half)
            ]
            if not wall["p"].buffer(0.0001).covers(sh.MultiPoint(points).envelope):
                continue
            pos = [along, along, round(level, 6)]
            pos[axis] = round(midpoint, 6)
            cut = dict(
                guid=wall["guid"],
                wall=wall["id"],
                centre_m=pos,
                axis=axis,
                opening_m=round(half * 2, 6),
                depth_m=round(stop - start, 6),
                approval="required",
            )
            yield cut, sign, face


def geometry(entry, cut, sign, face, spec, fan, offset, mm, air):
    axis = cut["axis"]

    def point(distance):
        p = cut["centre_m"].copy()
        p[axis] = round(face + sign * distance, 6)
        return p

    t, h, f = entry["terminal"], entry["hood"], entry["fan"]
    net = dict(nodes={}, ducts={})
    supply = entry["code"] == "S"
    for mark, kind, delta, width, name in (
        (
            t,
            "terminal",
            -spec["room_offset_m"],
            spec["terminal_size_m"],
            ("Outdoor supply" if supply else "Room exhaust")
            if entry.get("balanced")
            else "Makeup"
            if supply
            else "Sanitary exhaust",
        ),
        (f, "AHU", offset, fan["size_m"], fan["id"]),
        (h, "hood", offset + spec["hood_offset_m"], spec["terminal_size_m"], h[:2]),
    ):
        if width < mm / 1000 + 0.04:
            raise ValueError("Spigot exceeds equipment")
        coords = point(delta)
        node = dict(
            floor=0, angle=0.0, xyz=coords, kind=kind, selection=name, size=[width] * 3
        )
        if mark == t:
            label = coords.copy()
            label[0] -= 0.88
            label[1] += 0.58
            node["label"] = label
        net["nodes"][mark] = node
    for key, a, b, system, role in (
        ("B" + t, f, t, entry["code"], "runout"),
        ("D" + h, h, f, h[:2], "weather"),
    ):
        left, right = net["nodes"][a], net["nodes"][b]
        p, q = left["xyz"].copy(), right["xyz"].copy()
        p[axis] = round(p[axis] - sign * left["size"][axis] / 2, 6)
        q[axis] = round(q[axis] + sign * right["size"][axis] / 2, 6)
        if sign * (p[axis] - q[axis]) < 0.15:
            raise ValueError("Insufficient connecting length")
        if not supply:
            a, b, p, q = b, a, q, p
        stub = dict(
            a=a,
            b=b,
            start=p,
            end=q,
            m=math.dist(p, q),
            q=entry["lps"] * 3.6,
            system=system,
            circuit=system + t,
            role=role,
        )
        net["ducts"][key] = pressure.resized(stub, mm, air)
    return net


def solids(circuit, spec, *, hood_travel=0):
    for mark, p, z, h in service_clearance.solids(circuit["network"]):
        if mark == circuit["entry"]["fan"]:
            p = p.buffer(spec["access_m"], join_style="mitre")
        if hood_travel and mark in (
            circuit["entry"]["hood"],
            "D" + circuit["entry"]["hood"],
        ):
            # Conservative plan envelope for the hood and its outside spool.
            p = p.buffer(hood_travel, join_style="mitre")
        yield mark, p, z, h


def screen(parts, entry, room, cut, scene, index, air, *, passing=()):
    gap = air["clearance_m"]
    for key, p, z, h in parts:
        if key == entry["terminal"]:
            if not room["p"].covers(p.buffer(gap)):
                raise ValueError("Grille clearance")
        if key in (entry["terminal"], cut["duct"]):
            if (
                z < room["z"] + air["free_m"] - 1e-6
                or h + gap > room["z"] + room["h"] + 1e-6
            ):
                raise ValueError("Ceiling height")
        for idx in index.query(p, predicate="dwithin", distance=gap):
            obj = scene[idx]
            if obj["guid"] == room["guid"] and key in (entry["terminal"], cut["duct"]):
                continue
            if key == cut["duct"] and (
                obj["guid"] == cut["guid"] or obj["guid"] in passing
            ):
                continue
            if min(h, obj["h"] + obj["z"]) > max(z, obj["z"]) - gap:
                raise ValueError("Obstruction " + obj["id"])


class NoWallPath(ValueError):
    """No branch through any of the wall positions under consideration."""


def variants(entry, scope, scene, air, spec, index, objects, *, refine=False):
    room = objects[entry["guid"]]
    walls = sorted(
        {
            w["wall"]
            for w in scope["rooms"][room["guid"]]["wall_boundaries"]
            if w["kind"] == "PHYSICAL" and w["boundary"] == "EXTERNAL"
        }
    )
    rejected = Counter()
    options = []
    for guid in walls:
        wall = objects.get(guid)
        if not wall or wall["kind"] != "WALL":
            continue
        for mm in sorted(spec["duct_mm"]):
            for cut, sign, face in candidates(
                room, wall, scene, spec, air, mm, refine=refine
            ):
                cut["duct"] = "B" + entry["terminal"]
                for offset in sorted(spec["fan_offsets_m"]):
                    for fan in spec["fans"]:
                        try:
                            net = geometry(
                                entry, cut, sign, face, spec, fan, offset, mm, air
                            )
                            duty = bank_exhaust.evaluate(entry, net, air, fan)
                            record = dict(
                                entry=entry,
                                network=net,
                                cut=cut,
                                duty=duty,
                                fan_offset_m=offset,
                            )
                            parts = list(
                                solids(
                                    record,
                                    spec,
                                    hood_travel=air.get("hood_tolerance_m", 0),
                                )
                            )
                            screen(parts, entry, room, cut, scene, index, air)
                        except ValueError as err:
                            rejected[str(err)] += 1
                            continue
                        # Compare feasible spools before moving more pipe outside.
                        options.append(
                            (
                                (offset, fan["size_m"], mm, duty["clean_w"]),
                                record,
                                parts,
                            )
                        )
    if not options:
        raise NoWallPath(
            "No eligible separate ventilation path for "
            + entry["guid"]
            + " / "
            + str(rejected.most_common(4))
        )
    return [(row, parts) for _, row, parts in sorted(options, key=lambda o: o[0])]


def prepare(model, scene, air):
    spec = bank_exhaust.requirements(air)
    scope = model["ifc_scope"]
    if not scope.get("separate_exhaust"):
        raise ValueError("Require the IFC door and fixture survey")
    study = scope["separate_exhaust"]
    objects = {o["guid"]: o for o in scene}
    index = sh.STRtree([o["p"] for o in scene])
    return {
        tag: variants(entry, scope, scene, air, spec, index, objects)
        for tag, entry in bank_exhaust.schedule(study).items()
    }


def hoods(circuits):
    return {
        row["entry"]["hood"]: row["network"]["nodes"][row["entry"]["hood"]]
        for row in circuits.values()
    }


def arrange(choices, banks, study, air, finish):
    """Prefer shorter air paths, but retain access, sound and drainage feasibility."""
    spec = air["separate_exhaust"]["system"]
    current = {
        key: v
        for bank in banks
        for key, v in bank["network"]["nodes"].items()
        if v["kind"] == "hood"
    }
    parts = [c for bank in banks for c in service_clearance.solids(bank["network"])]
    rejected = Counter()
    gap = air["clearance_m"]

    def conflict(row, shapes, base, weather):
        mark = row["entry"]["hood"]
        pos = row["network"]["nodes"][mark]["xyz"]
        for k, v in weather.items():
            if (
                v["selection"] != mark[:2]
                and math.dist(pos[:2], v["xyz"][:2]) < air["minimum_weather_spacing_m"]
            ):
                return "Intake to exhaust separation " + k
        return service_clearance.blocked([s[1:] for s in shapes], base, gap, None)

    keep = {}
    for tag, proposals in choices.items():
        keep[tag] = []
        for row, shapes in proposals:
            reason = conflict(row, shapes, parts, current)
            if reason:
                rejected[tag + " / " + reason] += 1
            else:
                keep[tag].append((row, shapes))
        if not keep[tag]:
            raise ValueError(
                "No coordinated separate ventilation path for "
                + tag
                + " / "
                + str(rejected.most_common(3))
            )
    order = sorted(keep, key=lambda k: (len(keep[k]), k))
    trials = 0

    def choose(i, taken, extra):
        nonlocal trials
        if i == len(order):
            trials += 1
            service = bank_exhaust.total(study, dict(sorted(taken.items())), spec)
            try:
                downstream = finish(service, extra)
            except ValueError as exc:
                rejected[str(exc)] += 1
                return None
            service["attempts"] = trials
            return dict(separate_exhaust=service, **downstream)
        tag = order[i]
        other = hoods(taken)
        for circuit, pieces in keep[tag]:
            if trials >= 256:
                return None
            reason = conflict(circuit, pieces, extra, other)
            if reason:
                rejected[reason] += 1
                continue
            result = choose(i + 1, {**taken, tag: circuit}, [*extra, *pieces])
            if result is not None:
                return result
        return None

    result = choose(0, {}, [])
    if result is None:
        raise ValueError(
            f"Separate ventilation search stopped after {trials} layouts / {rejected.most_common(3)}"
        )
    return result
