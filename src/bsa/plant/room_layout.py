"""Develop separate recirculation circuits from surveyed rooms and a load brief.

No geometry or routing decisions are read from the project as executable code.
The ordinary routed plan is the sole model, drawing and change source.
"""

from copy import deepcopy

import shapely as sh

from bsa.field import spaces
from bsa.split_system import ifc_cells
from . import envelope_inputs, room_outdoor, room_outlets, room_plant
from . import room_thermal, routed_fans, service_passage
from .design_fields import fields, identity, vector
from .room_candidate import (
    MAX_PAIRS as MAX_PAIRS,
    local as local,
)
from .room_clearance import check as check
from .route_geometry import access as access
from .room_thermal import requirement as requirement
from .wenta import number

SCHEMA = "bsa.routed-layout/1"
SCOPE = "local_recirculation_only"


def validate(spec, sha):
    fields(
        spec,
        "schema ifc_sha256 source service rooms loads clearance limits cp_j_kgk delta_k reserve_fraction max_plan_distance_m min_separation_m min_run_m run_k terminal joint units",
        "thermal fan_control ventilation plant exterior simulation supply_outlets",
    )
    if (
        spec["schema"] != SCHEMA
        or spec["ifc_sha256"] != sha
        or spec["service"] != (room_outdoor.SERVICE if "ventilation" in spec else SCOPE)
        or not isinstance(spec["source"], str)
        or not spec["source"].strip()
    ):
        raise ValueError(
            "Specify the IFC, layout assumptions and local recirculation scope with any separate ventilation"
        )
    if (
        not isinstance(spec["rooms"], dict)
        or not spec["rooms"]
        or not isinstance(spec["loads"], dict)
        or spec["rooms"].keys() != spec["loads"].keys()
    ):
        raise ValueError("One explicit room load basis per selected room required")
    if "thermal" in spec:
        room_thermal.validate(spec["thermal"], spec)
    if "ventilation" in spec:
        room_outdoor.validate(spec)
    if "plant" in spec:
        room_plant.validate(spec)
    if "exterior" in spec:
        from . import routed_exterior

        if not {"plant", "ventilation"} <= spec.keys():
            raise ValueError(
                "Specify outdoor equipment and balanced paths for exterior review"
            )
        routed_exterior.validate(spec["exterior"])
    if "simulation" in spec:
        envelope_inputs.validate(spec)
    for key, load in spec["loads"].items():
        identity(key)
        if "thermal" in spec:
            fields(
                load,
                "sensible_w_m2 fixed_sensible_w min_m3h base_fraction roof_fraction",
                "people",
            )
            for name in ("base_fraction", "roof_fraction"):
                room_thermal.fraction(load[name], name)
            if "people" in load and (
                type(load["people"]) is not int or load["people"] < 1
            ):
                raise ValueError("Specify a positive room count")
        else:
            fields(load, "sensible_w_m2 fixed_sensible_w min_m3h")
        for k, v in load.items():
            number(v, k)
    for k in (
        "cp_j_kgk",
        "delta_k",
        "max_plan_distance_m",
        "min_separation_m",
        "min_run_m",
    ):
        number(spec[k], k, positive=True)
    for k in ("reserve_fraction", "run_k"):
        number(spec[k], k)
    number(spec["limits"]["rho"], "air density", positive=True)
    fields(spec["clearance"], "clearance_m free_m opening_head_m opening_margin_m")
    for k, v in spec["clearance"].items():
        number(v, k, positive=True)
    fields(spec["terminal"], "size selection loss_pa min_m3h max_m3h")
    fields(spec["joint"], "size selection")
    number(spec["terminal"]["min_m3h"], "minimum outlet duty")
    number(spec["terminal"]["max_m3h"], "maximum outlet duty", positive=True)
    number(spec["terminal"]["loss_pa"], "terminal loss")
    if spec["terminal"]["min_m3h"] > spec["terminal"]["max_m3h"]:
        raise ValueError("Terminal duty range")
    if not isinstance(spec["units"], list) or not 1 <= len(spec["units"]) <= 16:
        raise ValueError("Select 1 to 16 unit options for this search")
    names = set()
    if "fan_control" in spec:
        fields(
            spec["fan_control"],
            "basis source pressure_basis control rho added_filter_pa minimum_retained_fraction",
        )
    for u in spec["units"]:
        fields(
            u,
            "size selection sensible_w max_m3h fixed_pa available_pa reserve_pa access_m"
            + (" heating_w cooling_w latent_w" if "thermal" in spec else "")
            + (" fan_options" if "fan_control" in spec else ""),
            "access_sides",
        )
        if "access_sides" in u:
            sides = u["access_sides"]
            if (
                not isinstance(sides, list)
                or not sides
                or any(type(v) is not int or v not in (-1, 1) for v in sides)
                or len(set(sides)) != len(sides)
            ):
                raise ValueError("Specify distinct service sides as +1 or -1")
        if "fan_control" in spec:
            routed_fans.validate(
                dict(spec["fan_control"], circuits=[], options=u["fan_options"]),
                spec["limits"]["rho"],
                "room unit",
            )
        for k in ("fixed_pa", "reserve_pa"):
            number(u[k], k)
        for k in ("sensible_w", "max_m3h", "available_pa", "access_m"):
            number(u[k], k, positive=True)
        if "thermal" in spec:
            for f in ("cooling_w", "heating_w", "latent_w"):
                number(u[f], f, positive=True)
            if max(u["sensible_w"], u["latent_w"]) > u["cooling_w"]:
                raise ValueError("Check total and component cooling capacities")
        if u["selection"] in names:
            raise ValueError("Ambiguous unit choice")
        names.add(u["selection"])
    for r in [spec["terminal"], spec["joint"], *spec["units"]]:
        vector(r["size"], True)
        s = r["selection"]
        if (
            not isinstance(s, str)
            or not s.isprintable()
            or not s.strip()
            or not s.isascii()
            or len(s) > 48
        ):
            raise ValueError("Supply short, distinct study product names")
    room_outlets.validate(spec)


def profiles(data, spec):
    selected = spec["rooms"]
    levels = spaces.parse(data)
    if any("cell" in r for r in selected.values()):
        rooms, _, _ = ifc_cells.resolve(
            data, selected, clearance_m=spec["clearance"]["clearance_m"]
        )
    else:
        by_guid = {
            r["guid"]: r
            for scene in levels.values()
            for r in scene
            if r["category"] == "area"
        }
        rooms = {}
        for k, r in selected.items():
            fields(r, "guid use")
            if r["guid"] not in by_guid:
                raise ValueError("Unknown room " + k)
            rooms[k] = by_guid[r["guid"]]
    if "thermal" in spec:
        room_thermal.conditions(data, rooms)
    return {k: dict(r, key=k) for k, r in rooms.items()}, levels


def develop(data, spec, sha, study):
    validate(spec, sha)
    rooms, levels = profiles(data, spec)
    source = {
        k: deepcopy(spec[k])
        for k in ("ifc_sha256", "source", "rooms", "clearance", "limits")
    }
    source.update(schema="bsa.routed-air/1", nodes={}, circuits={})
    if "exterior" in spec:
        source["exterior"] = deepcopy(spec["exterior"])
    study.update(
        schema="bsa.room-layout-study/1",
        brief=spec,
        rooms={},
        screening=(
            "Two assumed perimeter cases. Verify wall exposure, openings, occupancy, equipment ratings and separate outdoor air treatment. "
            if "thermal" in spec
            else "Applied room sensible loads. "
        )
        + (
            "Selected rooms with proposed separate ventilation only. Verify delivery, re-entry, treatment, throw, acoustics and annual performance."
            if "ventilation" in spec
            else "Recirculation only. No outdoor air, throw, acoustics or annual performance verified."
        ),
    )
    for _, key in service_passage.order(spec, rooms):
        local_plan = service_passage.initial(spec, key, rooms, levels, source, study)
        for part, entries in local_plan.items():
            source.setdefault(part, {}).update(entries)
    return source


def audit(data, study, plan):
    """Recheck the complete model, including unaffected rooms, after every change."""
    spec = study["brief"]
    rooms, levels = profiles(data, spec)
    if rooms.keys() != study["rooms"].keys():
        raise ValueError("Room inventory changed during review")
    current = {}
    for key, r in study["rooms"].items():
        room = rooms[key]
        chosen = r["initial"]
        (unit,) = [u for u in spec["units"] if u["selection"] == chosen["selection"]]
        tag = chosen["unit"]
        circuits = {k for k, v in plan["pressure"].items() if v["final"]["root"] == tag}
        members = {
            v
            for name, run in plan["ducts"].items()
            if run["circuit"] in circuits
            for v in (name, run["a"], run["b"])
        }
        demand = requirement(spec, room)
        if demand.get("thermal") != r.get("thermal"):
            raise ValueError("Thermal evidence changed at " + key)
        current[key] = check(
            spec,
            room,
            plan,
            unit,
            tag,
            members,
            levels[room["floor"]],
            demand,
            side=chosen["access"]["side"],
        )
    if "ventilation" in spec:
        room_outdoor.audit(spec, rooms, levels, plan, current)
    if "plant" in spec or "intake_drain" in spec.get("ventilation", {}):
        room_plant.audit(spec, study, rooms, levels, current, plan)
    study["issued"] = current
    for _, item in room_outdoor.equipment(current):
        mark = item["unit"]
        node = plan["nodes"][mark]
        idx = node["floor"]
        name = "MA-" + mark
        bay = item["access"]
        height = node["size"][2]
        base = node["xyz"][2] - height / 2
        plan["levels"][idx]["objects"][name] = [
            dict(
                z=base,
                h=height,
                rings=[list(map(list, sh.from_wkt(bay["wkt"]).exterior.coords))],
            )
        ]
        bay.update(mark=f"AT Floor {idx + 1} {name}", z_m=base, height_m=height)
    plan["room_layout"] = study
    plan["source_pending"].append({"reason": study["screening"]})


def verify_bays(plan, observed):
    """Check the surveyed maintenance volumes in a fresh Revit process."""
    from .soffit_edge import check_solid

    expected = dict(room_outdoor.equipment(plan["room_layout"]["issued"]))
    by_mark = {row["mark"]: row for row in observed}
    if len(observed) != len(expected) or set(by_mark) != {
        r["access"]["mark"] for r in expected.values()
    }:
        raise ValueError("Missing or repeated maintenance zones")
    checked = {}
    for key, item in expected.items():
        bay = item["access"]
        rec = by_mark[bay["mark"]]
        check_solid(bay, rec, "maintenance space " + key)
        checked[key] = dict(
            id=rec["id"],
            unit=item["unit"],
            mark=rec["mark"],
            volume_m3=rec["volume_m3"],
        )
    return checked
