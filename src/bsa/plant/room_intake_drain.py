"""Separate, trapped outdoor air unit outlet to a proposed exterior air break."""

from copy import deepcopy
import math

import shapely as sh

from . import routed_air, routed_context, routed_piping, routed_sleeves


def validate(cfg):
    drain = cfg["intake_drain"]
    routed_air.fields(
        drain,
        "basis source selection size access_m runs_m grade boundary manning_n density_kg_m3 latent_j_kg C",
    )
    line = drain["C"]
    routed_air.fields(
        line, "offsets_m nominal_mm bore_mm od_mm insulation_mm", "height_offset_m"
    )
    options = line["offsets_m"]
    if (
        not isinstance(options, list)
        or not 1 <= len(options) <= 8
        or any(
            type(v) not in (int, float) or not math.isfinite(v)
            for v in [*options, line.get("height_offset_m", 0)]
        )
        or len(set(options)) != len(options)
    ):
        raise ValueError("List distinct approved intake outlet offsets")


def options(spec, room, tag, node, wall):
    from .room_plant import connections_at_wall

    cfg = spec["ventilation"]
    cabinet = dict(cfg["intake"])
    for alt in spec.get("simulation", {}).get("intake_coils", {}).get("options", []):
        cabinet["cooling_w"] = max(cabinet["cooling_w"], alt["cooling_w"])
    drain = deepcopy(cfg["intake_drain"])
    for offset in drain["C"].pop("offsets_m"):
        drain["C"]["offset_m"] = offset
        yield (
            offset,
            connections_at_wall(
                dict(drain=drain), room, tag, node, cabinet, (1, -1), wall
            ),
        )


def place(spec, room, scene, wall, plan, row, record):
    """Check the assembly against its own duct, hood, tap, sleeve and access
    before selecting a candidate. The joined design still passes full review.
    """
    tag = row["result"]["unit"]
    if room.get("soffit_edge") or room.get("ceiling_reserve"):
        raise ValueError("Resolve the intake soffit before attaching drainage")
    if wall["id"] != row["result"]["wall"]:
        raise ValueError("Different intake wall")
    node = plan["nodes"][tag]
    z = node["xyz"][2]
    half = node["size"][2] / 2
    bay = (tag, row["zone"], z - half, z + half)
    policy = spec["clearance"]
    shapes = routed_context.parts(plan, policy["clearance_m"])
    cuts = routed_context.obstacles(plan, scene, shapes, policy)
    context = [*scene, dict(room, id=room["key"], category="area")]
    rejected = []
    for offset, line in options(spec, room, tag, node, wall):
        payload = {tag: line}
        allowed = routed_sleeves.permissions(payload, {room["key"]: room})
        trial = deepcopy(plan)
        trial["source_pending"] = []

        def check(equipment, pipes):
            routed_sleeves.review(
                trial,
                equipment,
                pipes,
                context,
                policy,
                allowed,
                air_cuts=cuts,
                access=[bay],
            )

        try:
            routed_piping.route(trial, payload, check)
        except ValueError as exc:
            record["holds"][str(exc)[:300]] += 1
            rejected.append(dict(offset_m=offset, reason=str(exc)[:300]))
            continue
        row["footprint"] = sh.union_all(
            [
                row["footprint"],
                *(p for _, p, _, _ in routed_sleeves.extents(**trial["services"])),
            ]
        )
        row["tap"] = dict(offset_m=offset, rejected=rejected)
        return payload
    raise ValueError("No approved gravity drain clear of the intake at " + tag)


def audit(spec, study, rooms, levels, current, plan, expected):
    for key in spec["ventilation"]["rooms"]:
        demand = current[key]["ventilation"]["intake"]
        tag = demand["unit"]
        room = rooms[key]
        from .room_outdoor import contacts

        walls = {
            w["guid"]: w
            for w, *_ in contacts(room, levels[room["floor"]])
            if w["id"] == demand["wall"]
        }
        if len(walls) != 1:
            raise ValueError("Unconfirmed drain penetration wall at " + tag)
        (wall,) = walls.values()
        saved = study["rooms"][key]["intake_tap"]
        (line,) = [
            g
            for x, g in options(spec, room, tag, plan["nodes"][tag], wall)
            if x == saved["offset_m"]
        ]
        expected[tag] = line
        demand["drain"] = dict(
            target=line["drain"]["target"],
            mark=line["drain"]["C"]["mark"],
            offset_m=saved["offset_m"],
        )
