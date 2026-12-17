"""Find straight service paths through selected, documented partition pairs.

The downstream host and every intervening room are verified again for each
individual pipe. A cabinet ray only shortlists possible passages.
"""

import math
import shapely as sh

from . import routed_air, room_outdoor


def permitted(rule, origin, keys):
    routed_air.fields(rule, "rooms source")
    rooms = rule["rooms"]
    if not (
        isinstance(rooms, list)
        and rooms
        and all(isinstance(t, str) and t in keys for t in rooms)
        and len(set(rooms)) == len(rooms)
        and origin not in rooms
        and isinstance(rule["source"], str)
        and rule["source"].strip()
        and rule["source"].isprintable()
    ):
        raise ValueError("Identify permitted transit rooms and the basis at " + origin)


def validate(ref):
    routed_air.fields(ref, "room wall_guid", "via source")
    routed_air.identity(ref["room"])
    if not isinstance(ref["wall_guid"], str) or not ref["wall_guid"].strip():
        raise ValueError("Identify the surveyed exterior wall")
    if "via" not in ref and "source" not in ref:
        return
    steps = ref.get("via")
    if (
        not isinstance(steps, list)
        or not steps
        or not isinstance(ref.get("source"), str)
        or not ref["source"].strip()
        or not ref["source"].isprintable()
    ):
        raise ValueError("Give the source and ordered room crossings")
    seen = {ref["room"]}
    hosts = {ref["wall_guid"]}
    for step in steps:
        routed_air.fields(step, "room wall_guid")
        routed_air.identity(step["room"])
        wall = step["wall_guid"]
        if (
            not isinstance(wall, str)
            or not wall.strip()
            or wall in hosts
            or step["room"] in seen
        ):
            raise ValueError("Repeated or missing room or host on a service passage")
        seen.add(step["room"])
        hosts.add(wall)


def partition(room, wall):
    return any(
        face["mark"] == wall.get("id")
        and face["wall"] == wall["guid"]
        and face["role"] == "partition"
        and face["opposite"] == "INTERNAL"
        for face in room["exposure"]["faces"]
    )


def shortlist(room, node, scene, rooms, rule):
    """Trace a normal from each equipment panel to an exposed face."""
    x, y = node["xyz"][:2]
    floor = room["floor"]
    valid = {
        k: rooms[k]
        for k in rule["rooms"]
        if rooms[k]["floor"] == floor
        and not rooms[k].get("soffit_edge")
        and not rooms[k].get("ceiling_reserve")
    }
    walls = [w for w in scene if w["kind"] == "WALL" and w["floor"] == floor]
    if not valid or not walls:
        return
    length = (
        max(math.dist((x, y), p) for w in walls for p in w["p"].exterior.coords) + 1
    )
    for i in range(4):
        angle = node["angle"] + i * math.pi / 2
        ray = sh.LineString(
            [(x, y), (x + length * math.cos(angle), y + length * math.sin(angle))]
        )
        hits = []
        for wall in walls:
            part = ray.intersection(wall["p"])
            if part.geom_type == "LineString" and part.length > 1e-5:
                hits.append((ray.project(part.centroid), wall, part))
        current = room
        via = []
        for _, wall, part in sorted(hits, key=lambda row: row[0]):
            start, end = (sh.Point(p) for p in (part.coords[0], part.coords[-1]))
            if current["p"].boundary.distance(start) > 1e-5:
                break
            if not partition(current, wall):
                if via and any(
                    side.distance(start) < 1e-5
                    for _, side, _, _ in room_outdoor.contacts(current, [wall])
                ):
                    yield (
                        (i % 2, 1 if i < 2 else -1),
                        dict(wall, via=via, basis=rule["source"]),
                    )
                break
            destinations = [
                v
                for v in valid.values()
                if v is not current
                and partition(v, wall)
                and v["p"].boundary.distance(end) < 1e-5
            ]
            if len(destinations) != 1:
                break
            current = destinations[0]
            via.append(dict(room=current["key"], wall_guid=wall["guid"]))


def path(ref, rooms):
    keys = [ref["room"], *[step["room"] for step in ref.get("via", [])]]
    walls = [*[step["wall_guid"] for step in ref.get("via", [])], ref["wall_guid"]]
    if any(k not in rooms for k in keys):
        raise ValueError("Missing passage room")
    return [(rooms[k], guid) for k, guid in zip(keys, walls, strict=True)]


def review(tag, line, path, scene, policy):
    """Confirm every segment against surveyed walls and the entire insulated strip."""
    from . import routed_sleeves

    a, b = line["start"], line["end"]
    axis = sh.LineString([a[:2], b[:2]])
    if axis.length <= 1e-5:
        raise ValueError("Missing plan route " + tag)
    radius = routed_sleeves.section(line) / 2000
    gap = policy["clearance_m"]
    floor = path[0][0]["floor"]
    previous = 0.0
    cuts = []
    for i, (room, guid) in enumerate(path):
        hosts = [
            w
            for w in scene
            if w.get("guid") == guid and w["kind"] == "WALL" and w["floor"] == floor
        ]
        if (
            len(hosts) != 1
            or room["floor"] != floor
            or room.get("ceiling_reserve")
            or room.get("soffit_edge")
        ):
            raise ValueError("Unverified room or service wall at " + tag)
        wall = hosts[0]
        final = i + 1 == len(path)
        if final:
            if not any(room_outdoor.contacts(room, [wall])):
                raise ValueError("Unconfirmed exterior wall for " + tag)
        elif not all(partition(p, wall) for p in (room, path[i + 1][0])):
            raise ValueError("Unconfirmed partition at " + tag + " / " + wall["id"])
        core = axis.intersection(wall["p"])
        if core.geom_type != "LineString" or core.length <= 1e-5:
            raise ValueError("Incomplete wall crossing " + tag)
        left, right = sorted(
            axis.project(sh.Point(p)) for p in (core.coords[0], core.coords[-1])
        )
        if left - previous <= 1e-5 or right >= axis.length - 1e-5:
            raise ValueError("Invalid host sequence " + tag)
        segment = sh.LineString([axis.interpolate(previous), axis.interpolate(left)])
        coord = room["p"]
        inside = coord.intersection(axis)
        if (
            inside.geom_type != "LineString"
            or abs(inside.length - segment.length) > 1e-5
            or not coord.buffer(1e-5).covers(
                segment.buffer(radius + gap, cap_style="flat")
            )
            or min(a[2], b[2]) - radius < room["z"] + policy["free_m"] - 1e-6
            or max(a[2], b[2]) + radius + gap > room["z"] + room["h"] + 1e-6
        ):
            raise ValueError(
                "Pipe outside service band at " + tag + " / " + room["key"]
            )
        c = routed_sleeves.opening(tag, line, room, wall, policy, axis, core)
        if not final:
            c["next_room"] = path[i + 1][0]["key"]
        cuts.append(c)
        previous = right
    return cuts


def retained(plan, changes):
    """Only hold lengths on unrelated services when a route crosses rooms."""
    groups = plan.get("service_design", {}).get("groups", {})
    if not any(
        g.get("passage", {}).get("via")
        for unit in groups.values()
        for g in unit.values()
    ):
        return {}
    selected = plan["service_design"]["selected"]
    return {
        g["target"]: selected[g["target"]]["run_m"]
        for unit in groups.values()
        for g in unit.values()
        if g["passage"]["room"] not in changes
    }


def crossings(plan, key, locks):
    """Occupied strips of through pipes and their external maintenance bays."""
    from . import routed_sleeves

    if not locks:
        return []
    targets = {
        g["target"]
        for unit in plan["service_design"]["groups"].values()
        for g in unit.values()
        if g["target"] in locks
        and any(v["room"] == key for v in g["passage"].get("via", []))
    }
    if not targets:
        return []
    floor = plan["services"]
    lines = {k: r for k, r in floor["pipes"].items() if r["b"] in targets}
    equipment = {k: floor["equipment"][k] for k in sorted(targets)}
    return [
        dict(
            id="Held-" + k,
            kind="RETAINED_SERVICE",
            category="reserved",
            p=p,
            z=low,
            h=high - low,
        )
        for k, p, low, high in routed_sleeves.extents(equipment, lines)
    ]


def order(spec, rooms):
    """Lay out potential transit rooms first without renumbering any device."""
    return sorted(
        enumerate(sorted(rooms), 1),
        key=lambda row: "transit" in spec.get("plant", {}).get(row[1], {}),
    )


def context(spec, key, rooms, source, study):
    group = spec.get("plant", {}).get(key, {})
    if "transit" not in group:
        return None
    from . import room_reselection

    known = {
        k: v["initial"]
        for k, v in study["rooms"].items()
        if k != key and rooms[k]["floor"] == rooms[key]["floor"] and "initial" in v
    }
    circuits = set()
    devices = set()
    for item in known.values():
        names, _, nodes = room_reselection.members(source, item["unit"], item)
        circuits.update(names)
        devices.update(nodes)
    prior = dict(nodes={}, ducts={})
    if circuits:
        network = dict(
            limits=spec["limits"],
            nodes={k: source["nodes"][k] for k in devices},
            circuits={k: source["circuits"][k] for k in circuits},
            fans={
                k: f
                for k, f in source["fans"].items()
                if set(f["circuits"]) <= circuits
            },
        )
        prior = routed_air.size_network(network)
    nearby = {k: v for k, v in source.get("services", {}).items() if k in devices}
    return rooms, prior, known, nearby


def moves(spec):
    """Sample in both directions with the smallest permitted spool as a scale."""
    step = spec["min_run_m"]
    for ratio in (0.75, 0.5, 1, 0.25):
        for sign in (1, -1):
            yield round(sign * ratio * step, 6)


def placements(shape, count, unit, spec, plant, move, transit):
    from . import room_trees

    for pos in room_trees.placements(shape, count, unit, spec, end_feed=plant):
        if move is None:
            yield pos
            continue
        if count != 1:
            continue

        x, y = pos["centre"]
        a = pos["angle"]
        dx, dy = -math.sin(a), math.cos(a)
        move_m, advance = (move, 0.0) if transit else move[:2]
        centre = x + move_m * dx + advance * dy, y + move_m * dy - advance * dx
        if not shape.contains(sh.Point(centre)):
            continue
        for flip in (1, -1):
            t = pos["offset"] * flip
            supply = (centre[0] + t * dx, centre[1] + t * dy)
            other = (centre[0] - t * dx, centre[1] - t * dy)
            if not all(shape.contains(sh.Point(pt)) for pt in (supply, other)):
                continue
            radius = room_trees.reach(shape, [supply])
            if radius <= spec["max_plan_distance_m"] + 1e-8:
                yield dict(
                    pos,
                    centre=centre,
                    radius=radius,
                    angle=a + (math.pi if flip < 0 else 0),
                    translate_m=[advance, move_m],
                )


def displaced(shape, count, unit, spec, plant, move, transit):
    if isinstance(move, dict):
        from .room_trees import retained_pairs

        yield from retained_pairs(shape, count, unit, spec, move)
        return
    variants = [move] if not transit or move is not None else [None, *moves(spec)]
    if count != 1 and transit:
        variants = [None]
    for offset in variants:
        yield from placements(shape, count, unit, spec, plant, offset, transit)


def alternatives(spec, rooms, origin, record, source):
    """Search away from the approaching bundle, retaining the ventilation pair.

    Use the current cabinet frame. The first band moves the new trunk clear
    of an inlet or outlet by one and a half spools. Refine the transverse
    offset in eighths of the brief's minimum run on both sides.
    """
    node = source["nodes"][record["unit"]]
    x, y = node["xyz"][:2]
    c, s = math.cos(node["angle"]), math.sin(node["angle"])
    dx, dy = x - rooms[origin]["p"].centroid.x, y - rooms[origin]["p"].centroid.y
    away = math.copysign(1.0, -dx * s + dy * c)
    # Prefer the side facing the interior for the cabinet service panel.
    face = (
        source.get("services", {})
        .get(record["unit"], {})
        .get("drain", {})
        .get("C", {})
        .get("tap_m")
    )
    sign = -math.copysign(1.0, (face[0] - x) * c + (face[1] - y) * s) if face else 1.0
    step = spec["min_run_m"]
    anchors = {}
    for side in record.get("ventilation", {}).values():
        hood = side["hood"]
        anchors[hood] = source["nodes"][hood]["xyz"]
    for advance in (sign * 1.5, 0, -sign * 1.5):
        for i in (12, 13, 11, 14, 10, 16, 8, 4):
            for side in (away, -away):
                yield (round(side * i * step / 8, 6), round(advance * step, 6), anchors)


def can_receive(room, origin, scene):
    """Only disturb the layout of a possible passage on the same level."""
    if (
        room["floor"] != origin["floor"]
        or room.get("ceiling_reserve")
        or room.get("soffit_edge")
    ):
        return False
    return any(
        w["kind"] == "WALL"
        and w["floor"] == room["floor"]
        and partition(room, w)
        and partition(origin, w)
        for w in scene
    )


def initial(spec, key, rooms, levels, source, study):
    """Retry one eligible neighbouring layout on an initial design only."""
    from . import room_layout, room_reselection
    from copy import deepcopy

    def calc(target, existing, evidence, move=None):
        room = rooms[target]
        index = sorted(rooms).index(target) + 1
        rec = evidence["rooms"][target] = {}
        return room_layout.local(
            spec,
            room,
            index,
            levels[room["floor"]],
            rec,
            room_outdoor.hoods(existing),
            context=context(spec, target, rooms, existing, evidence),
            move=move,
        )

    try:
        return calc(key, source, study)
    except ValueError as first:
        rule = spec.get("plant", {}).get(key, {}).get("transit")
        old = study["rooms"][key]
        if not rule or not old.get("plant_holds"):
            raise
        changes = study.setdefault("passage_trials", [])
        trace = dict(room=key, reason=str(first), holds=old["plant_holds"], attempts=[])
        changes.append(trace)
        # Keep every surveyed boundary, approved passage, local device and hood
        # reservation. Empty room evidence removes just the other MEP systems
        # from context(). A diagnostic fit can never enter the issued network.
        probe = dict(rooms={})
        try:
            calc(key, source, probe)
        except ValueError as exc:
            holds = probe["rooms"][key].get("plant_holds")
            if holds:
                trace["origin_holds"] = holds
                raise ValueError(
                    f"No sampled service path for {key} even without adjacent equipment. "
                    "Check the origin layout, connections and permitted walls. "
                    + str(exc)
                ) from exc
        for neighbor in sorted(rule["rooms"]):
            if (
                neighbor not in study["rooms"]
                or rooms[neighbor]["floor"] != rooms[key]["floor"]
            ):
                continue
            former = study["rooms"][neighbor]["initial"]
            if not can_receive(
                rooms[neighbor], rooms[key], levels[rooms[key]["floor"]]
            ):
                continue
            if former["pairs"] != 1 or "transit" in spec.get("plant", {}).get(
                neighbor, {}
            ):
                continue
            names, _, devices = room_reselection.members(source, former["unit"], former)
            clean = deepcopy(source)
            for field, marks in [
                ("nodes", devices),
                ("circuits", names),
                ("services", devices),
            ]:
                for mark in marks:
                    clean.get(field, {}).pop(mark, None)
            for fan, row in list(clean.get("fans", {}).items()):
                if set(row["circuits"]) & names:
                    del clean["fans"][fan]
            for offset in alternatives(spec, rooms, key, former, source):
                log = dict(neighbour=neighbor, move_m=list(offset[:2]))
                trace["attempts"].append(log)
                candidate = deepcopy(clean)
                trial = dict(rooms=study["rooms"].copy())
                try:
                    alternative = calc(neighbor, candidate, trial, offset)
                    for field, items in alternative.items():
                        candidate.setdefault(field, {}).update(items)
                    fitted = calc(key, candidate, trial)
                    match = trial["rooms"][key]["plant_choice"]
                    if not any(row["room"] == neighbor for row in match.get("via", ())):
                        raise ValueError(
                            "The alternative does not use this transit room"
                        )
                except ValueError as exc:
                    log["reason"] = str(exc)[:450]
                    continue
                mark = former["unit"]
                trace.update(
                    before=former,
                    after=trial["rooms"][neighbor]["initial"],
                    unit=mark,
                    before_xyz=source["nodes"][mark]["xyz"],
                    after_xyz=candidate["nodes"][mark]["xyz"],
                )
                log["chosen"] = True
                source.clear()
                source.update(candidate)
                study.update(trial)
                return fitted
        raise ValueError(
            "No clear passage for "
            + key
            + " within the tested cabinet and route options. "
            + str(first)
        ) from first
