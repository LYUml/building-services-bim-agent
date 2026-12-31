"""Two explicit exposure cases for local equipment and separate outdoor air duties."""

import math

from .design_fields import fields
from .wenta import number


def fraction(value, name):
    number(value, name)
    if value > 1:
        raise ValueError("Expected fraction for " + name)


def validate(cfg, spec):
    fields(
        cfg,
        "source hot_c cool_c cold_c heat_c wall glass base roof solar_glass_w_m2 ach latent_heat delta_w window_fraction door_fraction uses",
    )
    if (
        not isinstance(cfg["source"], str)
        or not cfg["source"].strip()
        or not isinstance(cfg["uses"], dict)
    ):
        raise ValueError("Identify envelope and outdoor air assumptions")
    for k in ("hot_c", "cool_c", "cold_c", "heat_c"):
        if type(cfg[k]) not in (float, int) or not math.isfinite(cfg[k]):
            raise ValueError("Check temperatures")
    if not cfg["cold_c"] < cfg["heat_c"] < cfg["cool_c"] < cfg["hot_c"]:
        raise ValueError("Inconsistent summer and winter temperatures")
    for k in ("wall", "glass", "base", "roof", "latent_heat"):
        number(cfg[k], k, positive=True)
    for k in ("ach", "solar_glass_w_m2", "delta_w"):
        number(cfg[k], k)
    for k in ("window_fraction", "door_fraction"):
        fraction(cfg[k], k)
    for r in spec["rooms"].values():
        if "cell" not in r or r["use"] not in cfg["uses"]:
            raise ValueError("Specify section cells and thermal uses")
    for key, profile in cfg["uses"].items():
        fields(profile, "m2_person sensible_w_person latent_w_person lps_person lps_m2")
        for k, v in profile.items():
            number(v, key + " " + k, positive=k == "m2_person")


def conditions(data, rooms):
    by_id = {
        c["id"]: (c, section)
        for section in data["enclosure_review"].values()
        for c in section["cells"]
    }
    for key, r in rooms.items():
        cell, section = by_id[r["id"]]
        e = cell.get("exposure", {})
        if not e.get("faces"):
            raise ValueError(
                "Room perimeter evidence " + key + " / " + e.get("reason", "missing")
            )
        r["exposure"] = dict(e, unassigned_openings=section["unassigned_openings"])


def evaluate(spec, room):
    from bsa.roomair.thermal_loads import duty

    cfg = spec["thermal"]
    key = room["key"]
    use = spec["rooms"][key]["use"]
    task = spec["loads"][key]
    area = room["p"].area
    p = cfg["uses"][use]
    profile = dict(
        p,
        outdoor=dict(
            method="Sum",
            lps_person=p["lps_person"],
            lps_m2=p["lps_m2"],
            fixed_lps=0,
            ach=0,
        ),
    )
    program = dict(
        basis="assumption",
        source=cfg["source"],
        uses={use: profile},
        rooms={key: dict(people=task["people"])} if "people" in task else {},
    )
    params = {
        k: cfg[k]
        for k in (
            "hot_c",
            "cool_c",
            "cold_c",
            "heat_c",
            "wall",
            "glass",
            "base",
            "roof",
            "ach",
            "latent_heat",
            "delta_w",
            "solar_glass_w_m2",
        )
    }
    params.update(
        cp=spec["cp_j_kgk"],
        rho=spec["limits"]["rho"],
        latent_w_m2=0,
        internal_w_m2=task["sensible_w_m2"] + task["fixed_sensible_w"] / area,
    )
    record = room["exposure"]
    envelope = dict(
        net_area_m2=area,
        h=room["h"],
        id=key,
        kind=use,
        base=task["base_fraction"],
        roof=task["roof_fraction"],
    )
    answers = {}
    for case in ("declared", "outdoors"):
        walls = {
            v["wall"]: v["contact_m"]
            for v in record["faces"]
            if v["role"] == "exposed"
            or (
                v["role"] == "unresolved"
                and (case == "outdoors" or v["declared_external"] is True)
            )
        }
        openings = {
            v["guid"]: v
            for v in record["openings"]
            if v["unbounded"] and v["wall"] in walls
        }
        glass = sum(
            v["area_m2"]
            * cfg["window_fraction" if v["kind"] == "WINDOW" else "door_fraction"]
            for v in openings.values()
        )
        length = sum(walls.values())
        if glass > length * room["h"] + 1e-7:
            raise ValueError("Glazing exceeds exposed wall")
        result = duty(
            dict(envelope, facade_m=length, glass_m2=glass),
            dict(loads=params, room_program=program),
            central_outdoor=True,
        )
        result["program"]["ventilation_system"] = (
            "Check proposed balanced paths separately. No field evidence."
            if key in spec.get("ventilation", {}).get("rooms", [])
            else "Independent neutral outdoor air required. Network excluded."
        )
        answers[case] = dict(
            facade_m=length, glass_m2=glass, openings=sorted(openings), **result
        )
    gains = answers["outdoors"]["program"]
    mass = gains["outdoor_lps"] * params["rho"] / 1000
    treatment = dict(
        lps=gains["outdoor_lps"],
        sensible_w=mass * params["cp"] * (params["hot_c"] - params["cool_c"]),
        latent_w=mass * params["latent_heat"] * params["delta_w"],
        heating_w=mass * params["cp"] * (params["heat_c"] - params["cold_c"]),
    )
    governed = {
        k: max(row[k] for row in answers.values())
        for k in ("sensible_w", "latent_w", "cooling_w", "heating_w")
    }
    return dict(
        cases=answers,
        envelope=record,
        people=gains["people"],
        outdoor=treatment,
        design=governed,
        required={k: v * (1 + spec["reserve_fraction"]) for k, v in governed.items()},
        thermal_verified=False,
        ventilation_delivered=False,
    )


def adequate(unit, demand):
    if "thermal" in demand:
        return all(unit[k] >= v for k, v in demand["thermal"]["required"].items())
    return unit["sensible_w"] >= demand["required_w"]


def requirement(spec, room):
    area = room["p"].area
    task = spec["loads"][room["key"]]
    w = area * task["sensible_w_m2"] + task["fixed_sensible_w"]
    thermal = {}
    if "thermal" in spec:
        thermal = evaluate(spec, room)
        w = thermal["design"]["sensible_w"]
    capacity = w * (1 + spec["reserve_fraction"])
    flow = 3600 * w / (spec["limits"]["rho"] * spec["cp_j_kgk"] * spec["delta_k"])
    # The additional capacity is held in reserve, not scheduled as airflow.
    q = max(flow, task["min_m3h"])
    if not math.isfinite(q + capacity) or q <= 0:
        raise ValueError("No positive room duty at " + room["key"])
    return dict(
        area_m2=area,
        load_w=w,
        required_w=capacity,
        required_m3h=q,
        **(dict(thermal=thermal) if thermal else {}),
    )
