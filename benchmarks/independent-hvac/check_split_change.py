"""Read-only occupancy change replay for split systems with dedicated ventilation."""

from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
import sys

import numpy as np
import shapely as sh

import check_details
import check_split_schematic
import check_ventilation_setout
from check_hourly import collect
from check_program import read, require, sha
from check_service_revision import tables


def programme(b, room):
    """Resolve a specified headcount or the brief density against surveyed geometry."""
    spec = b["room_program"]
    override = spec["rooms"].get(room["id"], {})
    use = spec["uses"][override.get("use", room["kind"])]
    vent = use["outdoor"]
    polygon = sh.from_wkt(room["wkt"])
    area = polygon.area
    require(
        polygon.is_valid and area > 0 and abs(area - room["net_area_m2"]) < 1e-5,
        "Survey area " + room["id"],
    )
    people = override.get("people", math.ceil(area / use["m2_person"]))
    require(type(people) is int and people > 0, "Occupancy " + room["id"])
    require(vent["method"] in ("Sum", "Maximum"), "Outdoor flow method")
    combine = max if vent["method"] == "Maximum" else math.fsum
    fresh = combine(
        (
            people * vent["lps_person"],
            area * vent["lps_m2"],
            vent["fixed_lps"],
            area * room["h"] * vent["ach"] / 3.6,
        )
    )
    return dict(
        people=people,
        outdoor_lps=fresh,
        sizing_fan_w=fresh / 1000 * vent["fan_pa"] / vent["fan_efficiency"],
        sensible_w=people * use["sensible_w_person"],
        latent_w=people * use["latent_w_person"],
    )


def duty(b, room, demand, study):
    """Rebuild coincident sensible, latent and winter watts before the selection reserve."""
    k = room["key"]
    load = b["loads"]
    area = sh.from_wkt(room["wkt"]).area
    glass = math.fsum(w["glass"] for w in room["edges"])
    opaque = (
        math.fsum(
            math.dist(w["a"], w["b"]) * room["h"] for w in room["edges"] if w["out"]
        )
        - glass
    )
    require(opaque >= -1e-5, "Glass exceeds envelope " + k)
    fabric = opaque * load["wall"] + glass * load["glass"]
    for side in ("roof", "base"):
        if room[side]:
            fabric += area * load[side]
    infiltration = area * room["h"] * load["ach"] / 3600
    outdoor = demand["outdoor_lps"] / 1000
    air_mass = (infiltration + outdoor) * load["rho"]
    conductance = fabric + air_mass * load["cp"]
    heat = study.get("heat_c", {}).get(k, load["heat_c"])
    if study:
        operating = study["attempts"][study["selected"]]
        heat = max(heat, operating.get("preheat", {}).get(k, heat))
    sensible = (
        conductance * (load["hot_c"] - load["cool_c"])
        + load["solar_glass_w_m2"] * glass
        + load["internal_w_m2"] * area
        + demand["sensible_w"]
        + demand["sizing_fan_w"]
    )
    latent = (
        air_mass * load["delta_w"] * load["latent_heat"]
        + load["latent_w_m2"] * area
        + demand["latent_w"]
    )
    return dict(
        sensible_w=sensible,
        latent_w=latent,
        cooling_w=sensible + latent,
        heating_w=conductance * (heat - load["cold_c"]),
    )


def hourly(series, spec, key, demand):
    clock = 1 + np.arange(8760) % 24
    occupied = np.isin(clock, spec["awake_hours"])
    running = np.isin(clock, spec["operating_hours"])
    require(occupied.any() and not (occupied & ~running).any(), "Availability")
    for source, variable, expected in (
        (
            key,
            "Zone Ventilation Standard Density Volume Flow Rate",
            demand["outdoor_lps"] / 1000 * running,
        ),
        (
            key + "SENSIBLE",
            "Other Equipment Convective Heating Energy",
            demand["sensible_w"] * 3600 * occupied,
        ),
        (
            key + "LATENT",
            "Other Equipment Latent Gain Energy",
            demand["latent_w"] * 3600 * occupied,
        ),
    ):
        actual = series(source, variable)
        require(
            np.allclose(actual, expected, atol=1e-7, rtol=1e-8), source + " " + variable
        )


def trace(row, parts, air, devices):
    """Compare actual port duties and selected equipment with the input catalogue."""
    key = row["key"]
    j = key[1:]
    unit = parts["U" + j]
    (device,) = [v for v in devices if v[:2] == [row["indoor"], row["outdoor"]]]
    q, size = device[5], device[8]
    require(
        unit["comment"] == " / ".join(device[:2])
        and q == row["q_lps"] > 0
        and size == row["diameter_mm"] > 0,
        "Selection " + key,
    )
    chain = [p + j for p in ("R", "BR", "U", "BS", "S")]
    for left, right in zip(chain, chain[1:]):
        require(
            air.has_edge(left, right) and abs(air[left][right]["lps"] - q) < 0.001,
            "Physical flow " + left + " to " + right,
        )
    for side in ("S", "R"):
        branch = parts["B" + side + j]
        require(abs(branch["diameter_mm"] - size) < 0.01, "Duct " + side + j)
    return dict(
        device=unit["comment"],
        outlet=parts["S" + j]["comment"],
        each_lps=q,
        diameter_mm=size,
        setout_m={
            k: [round(v, 5) for v in parts[k + j]["origin_m"]]
            for k in ("S", "R", "U", "O")
        },
    )


def measure(root):
    info = read(root / "issue.json")
    for key, path in (
        ("Model", "inputs/building.json"),
        ("Brief", "inputs/brief.json"),
        ("Proposal", "plan.json"),
        ("Annual", "energy/annual.json"),
    ):
        require(sha(root / path) == info["sha256"][key], path)
    review = root / "NativeReview"
    require(
        sha(review / "check.json") == info["native_review"]["review_sha256"],
        "Reopen receipt",
    )
    record = read(review / "check.json")["native"]
    require(
        sha(review / "services.json") == record["capture_sha256"]
        and record["sha256"] == info["sha256"]["Revit"],
        "Second reopen",
    )
    details = check_details.check(root)
    diagram = check_split_schematic.verify(root)
    capture = read(review / "services.json")
    cells = tables(capture, read(root / "reopened.json")["items"])
    parts, air, _ = check_split_schematic.inventory(root)
    b = read(root / "inputs/brief.json")
    rooms = read(root / "inputs/building.json")["zones"]
    plan = read(root / "plan.json")
    rows = plan["rooms"]
    annual = read(root / "energy/annual.json")
    measured = {}
    for room in rooms:
        key = room["key"]
        group = [r for r in rows if r["room"] == room["id"]]
        demand = programme(b, room)
        loads = duty(b, room, demand, plan.get("control_study", {}))
        for field, value in loads.items():
            require(
                abs(value - math.fsum(r[field] for r in group)) < 0.01,
                "Room duty " + key + " " + field,
            )
        fresh = parts["VS" + key[1:]]["connectors"]
        require(
            len(fresh) == 1
            and abs(fresh[0]["flow_m3h"] / 3.6 - demand["outdoor_lps"]) < 0.001,
            "Outdoor supply " + key,
        )
        circuits = {r["key"]: trace(r, parts, air, b["devices"]) for r in group}
        require(group and len(circuits) == len(group), "Circuit membership " + key)
        measured[key] = dict(
            source_room=room["id"],
            demand=demand,
            circuits=circuits,
            recirculation_lps=sum(t["each_lps"] for t in circuits.values()),
            **loads,
        )
    require(
        len(measured) == len(rooms)
        and sum(len(r["circuits"]) for r in measured.values()) == len(rows),
        "Zone coverage",
    )
    for mode in ("base", "near_rating"):
        sql = root / "energy" / mode / "eplusout.sql"
        require(sha(sql) == annual[mode]["sql_sha256"], "Hourly SQL " + mode)
        with closing(
            sqlite3.connect(sql.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            series = collect(db)
            for key, t in measured.items():
                hourly(series, b["simulation"], key, t["demand"])
    return dict(
        rooms=measured,
        cells=cells,
        ventilation_mm=check_ventilation_setout.verify(root, parts),
        diagrams=diagram["sheets"],
        outlines=sum(len(v) for v in details["overview_branch_mm"].values())
        + sum(len(v["branch_mm"]) for v in details["detail"]),
    )


def delta(before, after, change):
    old, new = before["rooms"], after["rooms"]
    require(old.keys() == new.keys() == change["rooms"].keys(), "Room inventory")
    results = {}
    for key, x in old.items():
        y = new[key]
        finding = change["rooms"][key]
        require(
            x["source_room"] == y["source_room"] == finding["source_room"],
            "Source identity " + key,
        )
        for field, state, time in (("before", x, "previous"), ("after", y, "current")):
            require(
                sorted(finding[field + "_keys"]) == sorted(state["circuits"])
                and abs(finding[field + "_cooling_w"] - state["cooling_w"]) < 0.01
                and abs(finding[time]["target_lps"] - state["recirculation_lps"])
                < 0.001,
                field + " revision " + key,
            )
        altered = x["circuits"] != y["circuits"]
        require(not finding["retained"] or not altered, "False retention " + key)
        results[key] = dict(
            people=[x["demand"]["people"], y["demand"]["people"]],
            outdoor_lps=[x["demand"]["outdoor_lps"], y["demand"]["outdoor_lps"]],
            recirculation_lps=[x["recirculation_lps"], y["recirculation_lps"]],
            cooling_w=[x["cooling_w"], y["cooling_w"]],
            heating_w=[x["heating_w"], y["heating_w"]],
            installation_changed=altered,
        )
    return results


def compare(previous, current):
    old, new = [read(root / "issue.json") for root in (previous, current)]
    require(
        old["sha256"]["IFC"] == new["sha256"]["IFC"]
        and sha(current / "revision.json") == new["sha256"]["Revision"],
        "Architecture or revision evidence",
    )
    change = read(current / "revision.json")
    require(
        sha(previous / "issue.json") == change["previous_issue_sha256"], "Prior issue"
    )
    before, after = map(measure, (previous, current))
    result = dict(before=before, after=after, change=delta(before, after, change))
    if (
        "comfort_changes" in change
        or "occupied_states" in read(current / "energy/annual.json")["base"]
    ):
        import check_hour_change

        result["hours"] = check_hour_change.verify(previous, current)
    return result


if __name__ == "__main__":
    print(
        json.dumps(
            compare(Path(sys.argv[1]), Path(sys.argv[2])), indent=2, allow_nan=False
        )
    )
