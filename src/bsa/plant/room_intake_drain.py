"""Dedicated intake condensers, paired lines and independent gravity drains."""

from copy import deepcopy
import math

import shapely as sh

from .wall_geometry import contacts
from . import design_fields, route_geometry, routed_piping, routed_sleeves


def validate(cfg):
    drain = cfg["intake_drain"]
    design_fields.fields(
        drain,
        "basis source selection size access_m runs_m grade boundary manning_n density_kg_m3 latent_j_kg C",
    )
    line = drain["C"]
    design_fields.fields(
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


def supported_duty(spec):
    """Net capacities must cover every coil the controller may select."""
    modes = [
        spec["ventilation"]["intake"],
        *spec.get("simulation", {}).get("intake_coils", {}).get("options", []),
    ]
    return {f: max(coil[f] for coil in modes) for f in ("cooling_w", "heating_w")}


def validate_dx(spec):
    from .room_plant import validate_taps
    from .wenta import number

    cfg = spec["ventilation"]
    pairs = cfg["intake_dx"]
    if (
        "intake_drain" not in cfg
        or not isinstance(pairs, dict)
        or not pairs
        or not pairs.keys() <= set(cfg["rooms"])
    ):
        raise ValueError(
            "Match dedicated intake condensers to ventilated rooms with drains"
        )
    required = supported_duty(spec)
    for key, group in pairs.items():
        design_fields.fields(
            group, "compatible dx cooling_w heating_w net_at_runs service_side"
        )
        if (
            group["compatible"] != cfg["intake"]["selection"]
            or group["net_at_runs"] is not True
        ):
            raise ValueError(
                "Confirm intake match and net outputs at the permitted runs in " + key
            )
        if type(group["service_side"]) is not int or group["service_side"] not in (
            -1,
            1,
        ):
            raise ValueError("Identify the intake service end in " + key)
        for f, duty in required.items():
            number(group[f], f, positive=True)
            if group[f] < duty:
                raise ValueError(f"Intake condenser below approved coil {f} in {key}")
        validate_taps("dx", group["dx"])


def options(spec, room, tag, node, wall):
    from .room_plant import connections_at_wall

    cfg = spec["ventilation"]
    cabinet = dict(cfg["intake"], **supported_duty(spec))
    drain = deepcopy(cfg["intake_drain"])
    extra = cfg.get("intake_dx", {}).get(room["key"], {})
    for offset in drain["C"].pop("offsets_m"):
        drain["C"]["offset_m"] = offset
        yield (
            offset,
            connections_at_wall(
                dict(extra, drain=drain), room, tag, node, cabinet, (1, -1), wall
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
    shapes = route_geometry.parts(plan, policy["clearance_m"])
    cuts = route_geometry.obstacles(plan, scene, shapes, policy)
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
    if room["key"] in spec["ventilation"].get("intake_dx", {}):
        raise ValueError("No clear intake pair and gravity drain at " + tag)
    raise ValueError("No approved gravity drain clear of the intake at " + tag)


def audit(spec, study, rooms, levels, current, plan, expected):
    for key in spec["ventilation"]["rooms"]:
        demand = current[key]["ventilation"]["intake"]
        tag = demand["unit"]
        room = rooms[key]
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
        if "dx" in line:
            group = spec["ventilation"]["intake_dx"][key]
            demand["plant"] = dict(
                unit=tag,
                wall=demand["wall"],
                ratings={k: group[k] for k in ("cooling_w", "heating_w")},
                targets={k: v["target"] for k, v in line.items()},
                total_m=sum(
                    math.dist(p["start"], p["end"])
                    for p in plan["services"]["pipes"].values()
                    if p["a"] == tag
                ),
            )
        demand["drain"] = dict(
            target=line["drain"]["target"],
            mark=line["drain"]["C"]["mark"],
            offset_m=saved["offset_m"],
        )
