"""Select common-face direct pipes with room air layouts before model issue."""

from copy import deepcopy
import math

import shapely as sh

from . import routed_air, routed_context, routed_piping, routed_sleeves, room_outdoor
from .wenta import number
from . import service_passage


def validate(spec):
    groups = spec["plant"]
    if (
        not isinstance(groups, dict)
        or not groups
        or not groups.keys() <= spec["rooms"].keys()
        or not {"thermal", "fan_control"} <= spec.keys()
    ):
        raise ValueError("Choose room plant with thermal loads and controlled fans")
    for key, group in groups.items():
        routed_air.fields(
            group, "dx drain cooling_w heating_w compatible", "reselection transit"
        )
        if "transit" in group:
            service_passage.permitted(group["transit"], key, spec["rooms"])
        for field in ("cooling_w", "heating_w"):
            number(group[field], field, positive=True)
        if "reselection" in group:
            from . import routed_capacity

            routed_capacity.validate(spec, key, group)
        options = group["compatible"]
        if (
            not isinstance(options, list)
            or not options
            or any(v not in [e["selection"] for e in spec["units"]] for v in options)
        ):
            raise ValueError("Supply the supported indoor selections at " + key)
        for kind in ("dx", "drain"):
            g = group[kind]
            validate_taps(kind, g)


def validate_taps(kind, g):
    if set(g) & {"target", "passage", "cooling_kw_th"}:
        raise ValueError("Plant marks, passages and drain capacity are derived")
    for code in ("C",) if kind == "drain" else ("L", "G"):
        dim = g[code]
        routed_air.fields(
            dim,
            "offset_m nominal_mm bore_mm od_mm insulation_mm",
            "height_offset_m",
        )
        for value in (dim["offset_m"], dim.get("height_offset_m", 0)):
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError("Specify finite connection offsets")


def connections(spec, room, tag, node, cabinet, face, wall):
    return connections_at_wall(
        spec["plant"][room["key"]], room, tag, node, cabinet, face, wall
    )


def connections_at_wall(group, room, tag, node, cabinet, face, wall):
    c, s = math.cos(node["angle"]), math.sin(node["angle"])
    axis, sign = face
    result = {}
    for kind, label in (("dx", "OD"), ("drain", "AB")):
        if kind not in group:
            continue
        g = deepcopy(group[kind])
        g.update(
            target=label + tag, passage=dict(room=room["key"], wall_guid=wall["guid"])
        )
        if "via" in wall:
            g["passage"].update(via=deepcopy(wall["via"]), source=wall["basis"])
        if kind == "drain":
            g["cooling_kw_th"] = cabinet["cooling_w"] / 1000
        for code in ("C",) if kind == "drain" else ("L", "G"):
            d = g[code]
            lateral = d.pop("offset_m")
            height = d.pop("height_offset_m", 0.0)
            point = [lateral, lateral]
            point[axis] = sign * node["size"][axis] / 2
            u, v = point
            x, y, z = node["xyz"]
            d.update(
                mark=code + tag,
                tap_m=[x + c * u - s * v, y + s * u + c * v, z + height],
            )
        routed_piping.validate(tag, kind, g)
        result[kind] = g
    return result


def sides(room, node, scene, rooms=None, transit=None):
    """Consider every surveyed outside contact reached by a cabinet normal."""
    if transit:
        yield from service_passage.shortlist(room, node, scene, rooms, transit)
    angle = node["angle"]
    x, y, _ = node["xyz"]
    for wall, segment, _, _ in room_outdoor.contacts(room, scene):
        distance = 2 * max(math.dist((x, y), p) for p in segment.coords)
        for i in range(4):
            a = angle + i * math.pi / 2
            ray = sh.LineString(
                [(x, y), (x + distance * math.cos(a), y + distance * math.sin(a))]
            )
            if ray.intersects(segment):
                yield (i % 2, 1 if i < 2 else -1), wall


def access(plan, records):
    for k, r in room_outdoor.equipment(records):
        node = plan["nodes"][r["unit"]]
        half = node["size"][2] / 2
        z = node["xyz"][2]
        yield k, sh.from_wkt(r["access"]["wkt"]), z - half, z + half


def choose(spec, room, index, scene, partial, metrics, record, context=None):
    key = room["key"]
    group = spec["plant"][key]
    tag = metrics["unit"]
    cabinet = next(u for u in spec["units"] if u["selection"] == metrics["selection"])
    if cabinet["selection"] not in group["compatible"] or any(
        group[k] < record["thermal"]["required"][k] for k in ("cooling_w", "heating_w")
    ):
        raise ValueError("Check outdoor unit capacity and indoor match at " + tag)
    if room.get("soffit_edge") or room.get("ceiling_reserve"):
        raise ValueError("Resolve the service room soffit before attaching plant")
    local = routed_air.size_network(dict(partial, limits=spec["limits"]))
    policy = spec["clearance"]
    rows = routed_context.parts(local, policy["clearance_m"])
    cuts = routed_context.obstacles(local, scene, rows, policy)
    check = dict(metrics)
    if key in room_outdoor.outdoor_rooms(spec):
        check["ventilation"] = {
            k: room_outdoor.path(spec, room, index, k, scene, local)["result"]
            for k in room_outdoor.PARTS
        }
    bays = list(access(local, {key: check}))
    rooms = {key: room}
    nearby = {}
    if "transit" in group:
        rooms, other, known, nearby = context
        for part in ("nodes", "ducts"):
            local[part].update(other[part])
        bays.extend(access(local, known))
        cuts = routed_context.obstacles(
            local, scene, routed_context.parts(local, policy["clearance_m"]), policy
        )
    trial_scene = [
        *scene,
        *(
            dict(r, id=k, category="area")
            for k, r in rooms.items()
            if r["floor"] == room["floor"]
        ),
    ]
    options = []
    holds = record.setdefault("plant_holds", {})
    for face, wall in sides(
        room, local["nodes"][tag], scene, rooms, group.get("transit")
    ):
        try:
            pair = connections(
                spec, room, tag, local["nodes"][tag], cabinet, face, wall
            )
            payload = {**partial.get("services", {}), tag: pair}
            combined = {**nearby, **payload}
            # Previously issued through pipes may also be in the neighbouring
            # system being tested. Do not test a pipe against its own reserve.
            current_scene = trial_scene
            if nearby:
                current_scene = [
                    s for s in trial_scene if s.get("kind") != "RETAINED_SERVICE"
                ]
            allowed = routed_sleeves.permissions(combined, rooms)
            trial = deepcopy(local)
            trial["source_pending"] = []

            def clearance(equipment, pipes):
                routed_sleeves.review(
                    trial,
                    equipment,
                    pipes,
                    current_scene,
                    policy,
                    allowed,
                    air_cuts=cuts,
                    access=bays,
                )

            if nearby:
                routed_piping.route(deepcopy(trial), payload, clearance)
            routed_piping.route(trial, combined, clearance)
        except ValueError as exc:
            message = str(exc)[:360]
            holds[message] = holds.get(message, 0) + 1
            continue
        pipes = trial["services"]["pipes"]
        cost = sum(
            math.dist(row["start"], row["end"])
            for row in pipes.values()
            if row["a"] in payload
        )
        options.append(
            (
                cost,
                payload,
                dict(
                    unit=tag,
                    axis=face[0],
                    sign=face[1],
                    wall=wall["id"],
                    wall_guid=wall["guid"],
                    **(dict(via=wall["via"]) if "via" in wall else {}),
                    total_m=cost,
                ),
            )
        )
    if not options:
        raise ValueError("No compatible direct pipe route at " + tag)
    _, services, chosen = min(options, key=lambda r: r[0])
    record["plant_choice"] = chosen
    partial["services"] = services


def select(spec, room, index, scene, choices, outdoor, record, context=None):
    for trial in sorted(choices, key=lambda r: r[0]):
        if outdoor:
            selected = room_outdoor.select(spec, [trial], outdoor, record)
            if not selected:
                continue
        _, network, metrics = trial
        try:
            choose(spec, room, index, scene, network, metrics, record, context)
        except ValueError as exc:
            holds = record.setdefault("plant_holds", {})
            holds[str(exc)] = holds.get(str(exc), 0) + 1
            continue
        return [trial]
    return []


def audit(spec, study, rooms, levels, current, plan):
    groups = plan["service_design"]["groups"]
    expected = {}
    if "intake_drain" in spec.get("ventilation", {}):
        from . import room_intake_drain

        room_intake_drain.audit(spec, study, rooms, levels, current, plan, expected)
    for key, group in spec.get("plant", {}).items():
        task = study["rooms"][key]
        proof = task["plant_choice"]
        if "upgrade" in proof:
            from . import routed_capacity

            group = routed_capacity.product(group, proof["upgrade"])
        local = current[key]
        tag = local["unit"]
        room = rooms[key]
        cabinet = next(u for u in spec["units"] if u["selection"] == local["selection"])
        matches = [
            (face, w)
            for face, w in sides(
                room,
                plan["nodes"][tag],
                levels[room["floor"]],
                rooms,
                group.get("transit"),
            )
            if w["guid"] == proof["wall_guid"]
            and w.get("via") == proof.get("via")
            and w["id"] == proof["wall"]
            and face == (proof["axis"], proof["sign"])
        ]
        if (
            len(matches) != 1
            or local["selection"] not in group["compatible"]
            or any(
                group[k] < task["thermal"]["required"][k]
                for k in ("cooling_w", "heating_w")
            )
        ):
            raise ValueError("Recheck plant match and exposed wall " + tag)
        expected[tag] = connections_at_wall(
            group, room, tag, plan["nodes"][tag], cabinet, *matches[0]
        )
        local["plant"] = dict(
            unit=tag,
            wall=proof["wall"],
            **(dict(via=proof["via"]) if "via" in proof else {}),
            total_m=sum(
                math.dist(p["start"], p["end"])
                for p in plan["services"]["pipes"].values()
                if p["a"] == tag
            ),
            ratings={k: group[k] for k in ("cooling_w", "heating_w")},
            targets={k: v["target"] for k, v in expected[tag].items()},
        )
    if expected != groups:
        raise ValueError("Updated product taps or routes require plant reselection")
    for tag, p, low, high in routed_sleeves.extents(**plan["services"]):
        for name, area, z, top in access(plan, current):
            gap = spec["clearance"]["clearance_m"]
            if (
                min(top, high) - max(z, low) > -gap + 1e-7
                and area.distance(p) < gap - 1e-7
            ):
                raise ValueError("Plant blocks maintenance " + name + " / " + tag)
