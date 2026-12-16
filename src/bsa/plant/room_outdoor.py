"""Develop dedicated balanced room ventilation on surveyed exterior wall contacts.

The outdoor unit in this module is an air handler for separate neutral
supply. Refrigerant plant, plume transport and on-site delivery are not inferred.
"""

from collections import Counter
import math

import shapely as sh
from shapely.geometry.polygon import orient

from . import room_intake_drain, routed_air, routed_context, routed_fans
from .routed_air import fields
from .wenta import number

SERVICE = "local_with_balanced_ventilation"
PARTS = ("intake", "extract")


def validate(spec):
    cfg = spec["ventilation"]
    fields(
        cfg,
        "rooms source hood terminal intake extract hood_clear_m opening_clear_m step_m",
        "intake_drain intake_dx",
    )
    if "intake_drain" in cfg:
        room_intake_drain.validate(cfg)
    selected = cfg["rooms"]
    if (
        not isinstance(selected, list)
        or not selected
        or any(not isinstance(k, str) or k not in spec["rooms"] for k in selected)
        or len(set(selected)) != len(selected)
        or not isinstance(cfg["source"], str)
        or not cfg["source"].strip()
        or "thermal" not in spec
        or "fan_control" not in spec
    ):
        raise ValueError(
            "Identify the ventilated rooms, treatment basis, fan control and thermal inputs"
        )
    if "intake_dx" in cfg:
        room_intake_drain.validate_dx(spec)
    for f in ("hood_clear_m", "opening_clear_m", "step_m"):
        number(cfg[f], f, positive=True)
    for kind in ("hood", "terminal", *PARTS):
        eq = cfg[kind]
        basic = "selection size min_m3h max_m3h "
        if kind in PARTS:
            fields(
                eq,
                basic
                + "fixed_pa available_pa reserve_pa access_m fan_options"
                + (
                    " heating_w cooling_w sensible_w latent_w"
                    if kind == "intake"
                    else ""
                ),
            )
            routed_fans.validate(
                dict(spec["fan_control"], circuits=[], options=eq["fan_options"]),
                spec["limits"]["rho"],
                kind,
            )
            if (
                kind == "intake"
                and max(eq["sensible_w"], eq["latent_w"]) > eq["cooling_w"]
            ):
                raise ValueError("Check total outdoor cooling capacity")
        else:
            fields(eq, basic + "loss_pa")
        routed_air.vector(eq["size"], True)
        if (
            not isinstance(eq["selection"], str)
            or not eq["selection"].strip()
            or len(eq["selection"]) > 40
        ):
            raise ValueError("Identify the selected " + kind)
        for k, v in eq.items():
            if k not in ("size", "selection", "fan_options"):
                number(
                    v,
                    k,
                    positive=k not in ("loss_pa", "min_m3h", "fixed_pa", "reserve_pa"),
                )
        if eq["min_m3h"] > eq["max_m3h"]:
            raise ValueError("Invalid ventilation duty range")


def treatment(spec, duty, watts):
    """Use the scheduled flow and allow all supply fan input as sensible heat."""
    cfg = spec["ventilation"]
    if duty["lps"] <= 0:
        raise ValueError("A positive outdoor duty is required")
    q = math.ceil(duty["lps"] * 36 - 1e-9) / 10
    for kind in ("hood", "terminal", *PARTS):
        if not cfg[kind]["min_m3h"] <= q <= cfg[kind]["max_m3h"]:
            raise ValueError(f"Outdoor duty {q:g} m3/h outside {kind} range")
    ratio = q / (3.6 * duty["lps"])
    sensible = ratio * duty["sensible_w"] + watts
    latent = ratio * duty["latent_w"]
    peak = dict(
        sensible_w=sensible,
        latent_w=latent,
        cooling_w=sensible + latent,
        heating_w=ratio * duty["heating_w"],
    )
    need = {k: v * (1 + spec["reserve_fraction"]) for k, v in peak.items()}
    for k, v in need.items():
        if v > cfg["intake"][k] + 1e-7:
            raise ValueError(
                f"Outdoor treatment requires {v:.2f} {k} including reserve"
            )
    return dict(
        required_lps=duty["lps"],
        scheduled_m3h=q,
        supply_fan_w=watts,
        peak=peak,
        required=need,
        field_verified=False,
    )


def contacts(room, scene):
    """Intersect room edges with the surveyed full external wall faces."""
    exposed = {
        r["mark"]: r["wall"]
        for r in room["exposure"]["faces"]
        if r["role"] == "exposed" and r["opposite"] == "EXTERNAL"
    }
    lines = list(orient(room["p"]).exterior.coords)
    for w in sorted((w for w in scene if w["id"] in exposed), key=lambda v: v["id"]):
        if w["guid"] != exposed[w["id"]] or w["kind"] != "WALL":
            raise ValueError("Missing exposed wall reference")
        for a, b in zip(lines, lines[1:]):
            length = math.dist(a, b)
            if length < 1e-6:
                continue
            u, v = ((y - x) / length for x, y in zip(a, b))
            # The left side of an anticlockwise edge points into the room.
            cross = [(x - a[0]) * v - (y - a[1]) * u for x, y in w["p"].exterior.coords]
            if abs(min(cross)) > 1e-5 or max(cross) <= 1e-5:
                continue
            line = sh.LineString([a, b])
            for edge in sh.get_parts(line.intersection(w["p"].buffer(1e-6))):
                if edge.length > 1e-5:
                    yield w, edge, math.atan2(v, u), max(cross)


def marks(index, kind):
    code = ("I" if kind == "intake" else "X") + f"{index:02d}"
    return {k: k + code for k in ("A", "H", "V", "F")}


def branch(spec, room, index, kind, point, angle, depth, q):
    cfg = spec["ventilation"]
    eq = cfg[kind]
    hood, end = cfg["hood"], cfg["terminal"]
    ids = marks(index, kind)
    fan, box, h, t = [ids[k] for k in ("F", "A", "H", "V")]
    z = (
        room["z"]
        + (
            spec["clearance"]["free_m"]
            + room["h"]
            - room.get("ceiling_reserve", {}).get("depth_m", 0)
            - spec["clearance"]["clearance_m"]
        )
        / 2
    )

    def xyz(d):
        return [point.x - math.sin(angle) * d, point.y + math.cos(angle) * d, z]

    def node(typ, part, d, **other):
        return dict(
            kind=typ,
            selection=part["selection"],
            size=part["size"],
            angle=angle,
            xyz=xyz(d),
            floor=room["floor"],
            **other,
        )

    run = spec["min_run_m"]
    offset = max(0.021, run / 2, spec["clearance"]["clearance_m"])
    at = offset + eq["size"][1] + run + end["size"][1] / 2
    nodes = {
        h: node(
            "hood",
            hood,
            -depth - offset - hood["size"][1] / 2,
            duty_m3h=q,
            loss_pa=hood["loss_pa"],
        ),
        box: node("AHU", eq, offset + eq["size"][1] / 2),
        t: node(
            "terminal",
            end,
            at,
            room=room["key"],
            label=xyz(at + end["size"][1] / 2 + 0.24),
            duty_m3h=q,
            loss_pa=end["loss_pa"],
        ),
    }
    circuits = {}
    for a, b, sys in (
        [(h, box, "OA"), (box, t, "S")]
        if kind == "intake"
        else [(t, box, "X"), (box, h, "EA")]
    ):
        c = sys + box[1:]
        circuits[c] = dict(
            unit=box,
            system=sys,
            fixed_pa=eq["fixed_pa"],
            available_pa=eq["available_pa"],
            reserve_pa=eq["reserve_pa"],
            ducts={"D" + c: dict(a=a, b=b, k=spec["run_k"])},
        )
    return dict(
        nodes=nodes,
        circuits=circuits,
        fans={
            fan: dict(
                spec["fan_control"], circuits=list(circuits), options=eq["fan_options"]
            )
        },
    )


def path(spec, room, index, kind, scene, plan):
    """Check one complete two-sided unit in a trial or the final network."""
    from .room_layout import access

    cfg = spec["ventilation"]
    ids = marks(index, kind)
    box, h, t, fan = [ids[k] for k in ("A", "H", "V", "F")]
    unit = cfg[kind]
    gap = spec["clearance"]["clearance_m"]
    nodes = {k: plan["nodes"][k] for k in (box, h, t)}
    ducts = {k: d for k, d in plan["ducts"].items() if box in (d["a"], d["b"])}
    systems = ("OA", "S") if kind == "intake" else ("X", "EA")
    expected = (
        {(h, box, "OA"), (box, t, "S")}
        if kind == "intake"
        else {(t, box, "X"), (box, h, "EA")}
    )
    if (
        len(ducts) != 2
        or {(d["a"], d["b"], d["system"]) for d in ducts.values()} != expected
    ):
        raise ValueError("Outdoor path changed at " + box)
    if nodes[t]["room"] != room["key"] or any(
        d["m"] < spec["min_run_m"] - 1e-6 for d in ducts.values()
    ):
        raise ValueError("Short or misassigned outdoor run at " + box)
    for k, v in ((box, unit), (h, cfg["hood"]), (t, cfg["terminal"])):
        selected = nodes[k]["selection"]
        if v["size"] != nodes[k]["size"] or (
            not selected.startswith(v["selection"] + " | " + fan + " ")
            if k == box
            else selected != v["selection"]
        ):
            raise ValueError("Outdoor equipment changed at " + k)
    part = dict(nodes=nodes, ducts=ducts)
    rows = routed_context.parts(part, gap)
    cuts = routed_context.obstacles(part, scene, rows, spec["clearance"])
    exposed = {w["id"]: w for w, _, _, _ in contacts(room, scene)}
    if (
        len(cuts) != 1
        or cuts[0]["wall"] not in exposed
        or ducts[cuts[0]["duct"]]["system"] != systems[0 if kind == "intake" else 1]
    ):
        raise ValueError("Use one verified exposed wall at " + box)
    cut = cuts[0]
    shapes = {k: p for k, p, _, _ in rows}
    usable = room["p"].buffer(-gap + 1e-7)
    if edge := room.get("soffit_edge"):
        usable = usable.difference(sh.from_wkt(edge["wkt"]))
    base = room["z"] + spec["clearance"]["free_m"]
    top = (
        room["z"] + room["h"] - room.get("ceiling_reserve", {}).get("depth_m", 0) - gap
    )
    for k, p, lo, hi in rows:
        if lo < base - 1e-6 or hi > top + 1e-6:
            raise ValueError("Outdoor service outside headroom at " + k)
        if k == h:
            if room["p"].intersects(p) or any(
                p.intersects(s["p"]) for s in scene if s["category"] == "area"
            ):
                raise ValueError("Hood on room side at " + h)
        elif k == cut["duct"]:
            if edge and p.intersects(sh.from_wkt(edge["wkt"])):
                raise ValueError("Outdoor run at soffit edge")
        elif not usable.covers(p):
            raise ValueError("Outside room setback at " + k)
    from .bank_space import cut_outline

    face = cut_outline(cut)
    clear = min(
        (
            min(shapes[h].distance(s["p"]), face.distance(s["p"]))
            for s in scene
            if s["category"] == "opening" or s["kind"] in ("WINDOW", "DOOR")
        ),
        default=None,
    )
    if clear is not None and clear < cfg["opening_clear_m"] - 1e-6:
        raise ValueError("Facade opening setback at " + h)
    node = nodes[box]
    info = cfg.get("intake_dx", {}).get(room["key"], {}) if kind == "intake" else {}
    bay = access(
        node,
        unit,
        usable,
        [p for k, p in shapes.items() if k != box],
        gap,
        side=info.get("service_side"),
    )
    zone = sh.from_wkt(bay["wkt"])
    z = node["xyz"][2]
    height = node["size"][2]
    routed_context.obstacles(
        part,
        scene,
        [("access", zone, z - height / 2, z + height / 2)],
        spec["clearance"],
    )
    trial = plan["fans"][fan]
    if trial["unit"] != box or trial["selected"] not in unit["fan_options"]:
        raise ValueError("Fan mapping at " + box)
    results = dict(
        unit=box,
        terminal=t,
        hood=h,
        fan=fan,
        selection=unit["selection"],
        wall=cut["wall"],
        probe=cut["probe"],
        opening_clear_m=clear,
        access=bay,
        loaded_w=trial["loaded"]["electric_w"],
        circuits=sorted(d["circuit"] for d in ducts.values()),
        q_m3h=plan["unit_m3h"][box][systems[0]],
    )
    return dict(
        result=results,
        footprint=sh.union_all([*shapes.values(), zone]),
        hood=shapes[h],
        outlet=shapes[t].centroid,
        external=face,
        zone=zone,
        marks={*shapes},
        angle=node["angle"],
    )


def room_space(plan, access):
    local = sh.from_wkt(access["wkt"])
    terminals = {"S": [], "E": []}
    shapes = [local]
    for k, p, _, _ in routed_context.bodies(plan):
        shapes.append(p)
        if plan["nodes"].get(k, {}).get("kind") == "terminal":
            (sys,) = [
                d["system"] for d in plan["ducts"].values() if k in (d["a"], d["b"])
            ]
            terminals[sys].append(p.centroid)
    return sh.union_all(shapes), terminals


def fits(spec, side, occupied, opposite):
    return side["footprint"].distance(occupied) >= spec["clearance"][
        "clearance_m"
    ] - 1e-7 and all(
        side["outlet"].distance(pt) >= spec["min_separation_m"] - 1e-7
        for pt in opposite
    )


def distances(spec, one, two):
    if (
        one["footprint"].distance(two["footprint"])
        < spec["clearance"]["clearance_m"] - 1e-7
    ):
        return None
    gap = one["hood"].distance(two["hood"])
    spacing = one["outlet"].distance(two["outlet"])
    if (
        gap < spec["ventilation"]["hood_clear_m"] - 1e-7
        or spacing < spec["min_separation_m"] - 1e-7
    ):
        return None
    return dict(hood_clear_m=gap, terminal_separation_m=spacing)


def pool(spec, room, index, scene, demand, record, protected):
    cfg = spec["ventilation"]
    task = demand["thermal"]["outdoor"]
    q = treatment(spec, task, 0)["scheduled_m3h"]
    audit = record["facade_search"] = dict(trials=0, holds=Counter(), skipped_layouts=0)
    sides = {k: [] for k in PARTS}
    for w, edge, angle, depth in contacts(room, scene):
        count = math.ceil(edge.length / cfg["step_m"])
        if audit["trials"] + 2 * (count + 1) > 2048:
            raise ValueError("Refine the room ventilation search interval")
        for j in range(count + 1):
            pos = edge.interpolate(j / count, normalized=True)
            for kind in PARTS:
                audit["trials"] += 1
                try:
                    network = branch(spec, room, index, kind, pos, angle, depth, q)
                    plan = routed_air.size_network(dict(network, limits=spec["limits"]))
                    row = path(spec, room, index, kind, scene, plan)
                    if kind == "intake":
                        treatment(spec, task, row["result"]["loaded_w"])
                        if "intake_drain" in cfg:
                            network["services"] = room_intake_drain.place(
                                spec, room, scene, w, plan, row, audit
                            )
                    peer = "extract" if kind == "intake" else "intake"
                    for other in protected:
                        if (
                            other["kind"] == peer
                            and row["hood"].distance(other["shape"])
                            < cfg["hood_clear_m"] - 1e-7
                        ):
                            raise ValueError("Protect adjacent room " + other["mark"])
                except ValueError as e:
                    audit["holds"][str(e)] += 1
                    continue
                sides[kind].append(dict(row, network=network))
    audit["eligible"] = {k: len(v) for k, v in sides.items()}
    if not all(sides.values()):
        why = audit["holds"].most_common(2) or ["No confirmed exterior contact"]
        raise ValueError(f"No paired facade positions for {room['key']} / {why}")
    return sides


def select(spec, choices, sides, record):
    # Retain the recirculation ranking. Within each candidate prefer low fan
    # input, then greater hood and terminal separation.
    for score, partial, result in sorted(choices, key=lambda row: row[0]):
        plan = routed_air.size_network(dict(partial, limits=spec["limits"]))
        occupied, terminals = room_space(plan, result["access"])
        incoming = [
            p for p in sides["intake"] if fits(spec, p, occupied, terminals["E"])
        ]
        outgoing = [
            p for p in sides["extract"] if fits(spec, p, occupied, terminals["S"])
        ]
        chosen = None
        for i in incoming:
            for o in outgoing:
                if not (info := distances(spec, i, o)):
                    continue
                rank = (
                    round(i["result"]["loaded_w"] + o["result"]["loaded_w"], 6),
                    -round(info["hood_clear_m"], 6),
                    -round(info["terminal_separation_m"], 6),
                )
                if chosen is None or rank < chosen[0]:
                    chosen = rank, i, o
        if chosen:
            if any("transit" in g for g in spec.get("plant", {}).values()):
                result["ventilation"] = {
                    k: side["result"]
                    for k, side in zip(("intake", "extract"), chosen[1:], strict=True)
                }
            for side in chosen[1:]:
                if "tap" in side:
                    record["intake_tap"] = side["tap"]
                for k, v in side["network"].items():
                    partial.setdefault(k, {}).update(v)
            return [(score, partial, result)]
        record["facade_search"]["skipped_layouts"] += 1
    return []


def hoods(source, omit=()):
    # Protect the other selected rooms, including during a linked load change.
    nodes = {
        k: n
        for k, n in source["nodes"].items()
        if n["kind"] == "hood" and k not in omit
    }
    return [
        dict(mark=k, kind="intake" if k.startswith("HI") else "extract", shape=p)
        for k, p, _, _ in routed_context.bodies(dict(nodes=nodes, ducts={}))
    ]


def outdoor_rooms(spec):
    return set(spec.get("ventilation", {}).get("rooms", []))


def audit(spec, rooms, levels, plan, current):
    """Rederive both air paths and the loads after sizing or any change."""
    gap = spec["clearance"]["clearance_m"]
    hoods_checked = []
    volumes = [
        (row["unit"], sh.from_wkt(row["access"]["wkt"])) for row in current.values()
    ]
    selected = outdoor_rooms(spec)
    for index, key in enumerate(sorted(rooms), 1):
        if key not in selected:
            continue
        r = rooms[key]
        pair = {
            kind: path(spec, r, index, kind, levels[r["floor"]], plan) for kind in PARTS
        }
        intake, extract = pair.values()
        geometry = distances(spec, intake, extract)
        if not geometry:
            raise ValueError("Independent ventilation separation at " + key)
        unit = current[key]["unit"]
        local = {
            k: d
            for k, d in plan["ducts"].items()
            if plan["pressure"][d["circuit"]]["final"]["root"] == unit
        }
        devices = {
            v: plan["nodes"][v] for d in local.values() for v in (d["a"], d["b"])
        }
        area, terms = room_space(
            dict(nodes=devices, ducts=local), current[key]["access"]
        )
        from .room_thermal import evaluate

        task = evaluate(spec, r)["outdoor"]
        demand = treatment(spec, task, intake["result"]["loaded_w"])
        for kind, row in pair.items():
            if not fits(spec, row, area, terms["E" if kind == "intake" else "S"]):
                raise ValueError("Recirculation clearance at " + key)
            entry = row["result"]
            if abs(entry["q_m3h"] - demand["scheduled_m3h"]) > 1e-6:
                raise ValueError("Unbalanced ventilation at " + entry["unit"])
            volumes.append((entry["unit"], row["zone"]))
            hoods_checked.append((kind, row["hood"], entry["hood"]))
        current[key]["ventilation"] = dict(
            **demand, **geometry, **{k: v["result"] for k, v in pair.items()}
        )
    for kind, p, tag in hoods_checked:
        if any(
            k != kind and p.distance(q) < spec["ventilation"]["hood_clear_m"] - 1e-7
            for k, q, _ in hoods_checked
        ):
            raise ValueError("Cross-room hood separation at " + tag)
    bodies = list(routed_context.bodies(plan))
    for i, (tag, shape) in enumerate(volumes):
        node = plan["nodes"][tag]
        z = node["xyz"][2]
        h = node["size"][2]
        for other, p, lo, hi in bodies:
            if (
                other != tag
                and min(z + h / 2, hi) - max(z - h / 2, lo) > -gap + 1e-7
                and p.distance(shape) < gap - 1e-7
            ):
                raise ValueError("Protected access " + tag + " / " + other)
        for v, p in volumes[:i]:
            if (
                plan["nodes"][v]["floor"] == node["floor"]
                and p.distance(shape) < gap - 1e-7
            ):
                raise ValueError("Overlapping access " + tag + " / " + v)


def equipment(issued):
    for k, r in issued.items():
        yield k, r
        if "ventilation" in r:
            for kind in PARTS:
                yield k + "/" + kind, r["ventilation"][kind]
