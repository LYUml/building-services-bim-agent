"""Source-bound room allowances and a single central-return supply tree."""

from collections import defaultdict
from copy import deepcopy
import math

from . import air_load, air_tree_flow, network
from .section_duty import (
    rectangular_area,
    rectangular_hydraulic_diameter,
    velocity,
)


def positive(x):
    return type(x) in (int, float) and math.isfinite(x) and x > 0


def room_loads(floor, order):
    if (
        floor["schema"] != "bsa.air-survey/1"
        or order["schema"] != "bsa.residential-brief/1"
        or floor["model_sha256"] != order["building_sha256"]
        or floor["level"] != order["level"]
    ):
        raise ValueError("Select the matching source model, primary storey and brief")
    source = order["basis"]
    uses = order["use_keywords"]
    groups = order["transfer_to"]
    targets = order["targets"]
    outlet = order["outlet"]
    if (
        not all(d.get("source") for d in (source, targets, outlet, order["loss"]))
        or not source.get("classification")
        or not order["revision"].get("basis")
    ):
        raise ValueError("Missing design basis")
    if not all(
        positive(v)
        for d in (targets, order["loss"], outlet, source)
        for k, v in d.items()
        if k not in ("type", "source", "classification", "url", "cooling_w_m2")
    ):
        raise ValueError("Invalid design condition")
    rooms = {r["number"]: r for r in floor["rooms"]}
    recognized = {r["uid"]: r for r in floor["recognized"]}
    if (
        len(rooms) != len(floor["rooms"])
        or set(recognized) != {r["uid"] for r in rooms.values()}
        or not set(groups) | set(groups.values()) <= set(rooms)
        or set(groups) & set(groups.values())
        or order["plant"] not in rooms
    ):
        raise ValueError("Ambiguous room or transfer binding")
    loads = []
    flow = defaultdict(float)
    for number, room in sorted(rooms.items()):
        matches = [
            k
            for k, words in uses.items()
            if any(w.casefold() in room["name"].casefold() for w in words)
        ]
        if len(matches) != 1:
            raise ValueError("Confirm room use " + number)
        (use,) = matches
        area = recognized[room["uid"]]["recognized_area_m2"]
        if abs(area - room["area_m2"]) > 0.02 or not positive(area):
            raise ValueError("Unverified area for " + number)
        row = dict(
            room=number, name=room["name"], use=use, area_m2=area, uid=room["uid"]
        )
        loads.append(row)
        if number == order["plant"] or use in order["excluded_uses"]:
            row["treatment"] = (
                "plant" if number == order["plant"] else "separate exhaust design"
            )
            continue
        zone = groups.get(number, number)
        inputs = {
            k: dict(
                value=area
                if k == "area"
                else source["cooling_w_m2"][use]
                if k == "cooling_allowance"
                else source[k],
                unit=u,
                source=room["uid"] if k == "area" else source["source"],
                classification="geometry-derived"
                if k == "area"
                else source["classification"],
            )
            for k, u in air_load.UNITS.items()
        }
        result = air_load.calculate(inputs)
        row.update(
            treatment="direct" if number == zone else "transfer",
            zone=zone,
            allowance=inputs["cooling_allowance"]["value"],
            kw=result["total_cooling_kW_thermal"],
            sensible_kw=result["sensible_trial_kW_thermal"],
            l_s=result["supply_flow_L_s"],
        )
        flow[zone] += row["l_s"]
    if set(flow) != {r["room"] for r in loads if r["treatment"] == "direct"}:
        raise ValueError("Transfer must resolve to a conditioned space")
    terminals = []
    for number, value in sorted(flow.items()):
        duty = math.ceil(value)
        count = math.ceil(
            duty
            / math.floor(
                targets["max_effective_m_s"] * outlet["effective_area_m2"] * 1000
            )
        )
        for i in range(count):
            q = duty // count + int(i < duty % count)
            terminals.append(dict(tag=f"SA-{number}-{i + 1}", room=number, l_s=q))
    return loads, terminals


def change(outlets, revision):
    changed = deepcopy(outlets)
    (selected,) = [t for t in changed if t["tag"] == revision["tag"]]
    selected["l_s"] += revision["extra_l_s"]
    if "xy" in selected:
        selected["xy"][0] += revision["east_delta_mm"]
    return changed


def select(floor, order, terminals):
    limits, outlet = order["targets"], order["outlet"]
    worst = 0
    for phase in (terminals, change(terminals, order["revision"])):
        worst = max(worst, sum(t["l_s"] for t in phase))
        for t in phase:
            u = t["l_s"] / 1000 / outlet["effective_area_m2"]
            if not limits["min_effective_m_s"] <= u <= limits["max_effective_m_s"]:
                raise ValueError("Terminal effective velocity out of range " + t["tag"])
    if worst * 1000 / outlet["return_neck_mm"] ** 2 > limits["return_max_m_s"]:
        raise ValueError("Insufficient return neck")
    choices = []
    for model in floor["equipment"]:
        if (
            model["family"] != order["family"]
            or not positive(model.get("flow_l_s"))
            or not positive(model.get("esp_pa"))
            or model["flow_l_s"] < worst
        ):
            continue
        supply = model["ports"]["SupplyAir"]
        if (
            supply["axis"] != [0, 0, 304.8]
            or model["ports"]["ReturnAir"]["axis"] != [0, -304.8, 0]
            or worst * 1000 / math.prod(supply["size"]) > limits["trunk_max_m_s"]
        ):
            continue
        choices.append(model)
    if not choices:
        raise ValueError("No compatible nominal family for both duties")
    return min(choices, key=lambda m: (m["flow_l_s"], m["type"]))


def section(flow, size, length, k, basis):
    a, b = [v / 1000 for v in size]
    speed = velocity(flow / 1000, rectangular_area(a, b))
    diameter = rectangular_hydraulic_diameter(a, b)
    density = basis["density"]
    re = speed * density * diameter / basis["viscosity_pa_s"]
    factor, regime = network.friction_factor(
        re, basis["roughness_mm"] / 1000 / diameter
    )
    if length < 0 or re < 4000:
        raise ValueError("Section outside turbulent positive-length envelope")
    pressure = 0.5 * density * speed**2 * (k + factor * length / 1000 / diameter)
    return dict(
        l_s=flow,
        size_mm=list(size),
        length_mm=length,
        speed=speed,
        k=k,
        pa=pressure,
        reynolds=re,
        factor=factor,
        regime=regime,
    )


def estimate(option, unit, order):
    """Split the main at each tap. Compare centreline air losses under declared trial conditions."""
    t, loss, basis = order["targets"], order["loss"], order["basis"]
    outlet = order["outlet"]
    s, r = [unit["ports"][k] for k in ("SupplyAir", "ReturnAir")]
    x, y = option["unit_xy"]
    start_y = y + s["offset"][1]
    previous = start_y
    z = t["main_z_mm"]
    terms = sorted(option["outlets"], key=lambda a: -a["xy"][1])
    tree = dict(root="AHU", sections=[], leaf_terminals={}, basis=order["source"])
    parent = "AHU"
    for term in terms:
        key = term["tag"]
        joint = "T-" + key
        tree["sections"].extend(
            [
                {"id": joint, "from": parent, "to": joint},
                {"id": key, "from": joint, "to": key},
            ]
        )
        tree["leaf_terminals"][key] = [key]
        parent = joint
    duties = air_tree_flow.aggregate(
        tree, [dict(id=p["tag"], maximum_flow_L_s=p["l_s"]) for p in terms]
    )
    flow = duties["section_flow_L_s"]
    return_len = y + r["offset"][1] - option["return_y"]
    total = duties["total_flow_L_s"]
    common = section(
        total,
        [outlet["return_neck_mm"]] * 2,
        return_len,
        loss["return_transition_k"],
        basis,
    )
    running = common["pa"] + loss["grille_pa"]
    length, elbow_count = return_len + t["cap_tail_mm"], 0
    paths, main = [], []
    for i, p in enumerate(terms):
        dx, dy = p["xy"]
        key = p["tag"]
        turn = dy < option["jog_y"] <= previous
        extra = abs(option["south_x"] - x) if turn else 0
        bends = int(i == 0) + 2 * int(turn)
        run = previous - dy + extra + (z - s["offset"][2] if i == 0 else 0)
        elbow_count += bends + 1
        upstream = section(
            flow["T-" + key],
            s["size"],
            run,
            bends * loss["elbow_k"] + (loss["through_k"] if i else 0),
            basis,
        )
        main.append(dict(to=key, **upstream))
        running += upstream["pa"]
        span = (
            abs(dx - (x if dy > option["jog_y"] else option["south_x"]))
            + z
            - t["terminal_z_mm"]
        )
        branch = section(
            flow[key],
            [outlet["neck_mm"]] * 2,
            span,
            loss["tap_k"] + loss["elbow_k"],
            basis,
        )
        paths.append(
            dict(
                tag=key,
                drop_pa=running + branch["pa"] + loss["diffuser_pa"],
                branch=branch,
            )
        )
        length += run + span
        previous = dy
    critical = max(paths, key=lambda a: a["drop_pa"])
    return dict(
        flow_l_s=total,
        centreline_m=length / 1000,
        elbows=elbow_count,
        main=main,
        return_section=common,
        paths=paths,
        critical_pa=critical["drop_pa"],
        index=critical["tag"],
        basis="Concept centreline incl. end tail and terminal envelopes. Constant sections and trial local losses.",
        unit_static_margin_pa=unit["esp_pa"] - critical["drop_pa"],
        price=None,
        comfort_verified=False,
    )
