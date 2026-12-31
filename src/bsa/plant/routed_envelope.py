"""Annual load geometry and device limits from the issued wall-cell design."""

import math
import re

import shapely as sh
from shapely import affinity

from bsa.roomair import energy, program
from bsa.split_system import wall_cells
from .design_fields import fields
from .wenta import number

CASES = ("declared", "outdoors")
RATINGS = {
    "Cooling": "cooling_w",
    "Sensible": "sensible_w",
    "Latent": "latent_w",
    "Heating": "heating_w",
}


def validate(spec):
    s = spec["simulation"]
    fields(
        s,
        "station notes epw_sha256 zone_timesteps_per_hour shgc light_w_m2 equipment_w_m2 gain_fraction_off awake_hours operating_hours met summer_clo winter_clo vr_ms sensitivity_ms pmv_limit ppd_limit comfort_fraction unmet_h_limit base_heating_cop base_cooling_cop min_coil_c max_coil_c outdoor_w filter targets",
        "humidity intake_coils",
    )
    if not {"thermal", "fan_control"} <= spec.keys():
        raise ValueError("Annual design requires room exposure and fan selections")
    if (
        not all(isinstance(s[k], str) and s[k].strip() for k in ("station", "notes"))
        or not isinstance(s["epw_sha256"], str)
        or not re.fullmatch("[0-9a-f]{64}", s["epw_sha256"])
        or spec.get("exterior", s)["epw_sha256"] != s["epw_sha256"]
        or s["filter"] not in ("loaded", "clean")
    ):
        raise ValueError("Identify one station, fan condition and control assumptions")
    program.validate_hours(s)
    check_targets(s["targets"], spec["thermal"])
    from . import routed_moisture, routed_intake

    routed_moisture.validate(spec)
    routed_intake.validate(spec)
    for k in set(s) - {
        "notes",
        "station",
        "epw_sha256",
        "awake_hours",
        "operating_hours",
        "filter",
        "targets",
        "humidity",
        "intake_coils",
    }:
        number(
            s[k],
            k,
            positive=k
            not in {
                "gain_fraction_off",
                "light_w_m2",
                "equipment_w_m2",
                "unmet_h_limit",
                "summer_clo",
                "winter_clo",
                "vr_ms",
                "sensitivity_ms",
            },
        )
    cfg = spec["thermal"]
    if (
        energy.zone_steps(spec) < 4
        or s["vr_ms"] == s["sensitivity_ms"]
        or max(s["gain_fraction_off"], s["shgc"], s["comfort_fraction"]) > 1
        or s["ppd_limit"] > 100
        or not 0.004 <= s["outdoor_w"] <= 0.02
        or not 6
        <= s["min_coil_c"]
        < cfg["heat_c"]
        < cfg["cool_c"]
        < s["max_coil_c"]
        <= 55
        or any(cfg[k] * 0.17 >= 1 for k in ("wall", "roof", "base"))
    ):
        raise ValueError(
            "Check simulation resolution, envelope, operating band and comfort tests"
        )
    for k, t in spec["loads"].items():
        if (
            t["base_fraction"] not in (0, 1)
            or t["roof_fraction"] not in (0, 1)
            or t["fixed_sensible_w"]
            or abs(t["sensible_w_m2"] - s["light_w_m2"] - s["equipment_w_m2"]) > 1e-6
        ):
            raise ValueError(
                "Annual model requires whole caps and matched area gains in " + k
            )


def check_targets(targets, cfg):
    if not isinstance(targets, list) or not 1 <= len(targets) <= 6:
        raise ValueError("Specify one to six seasonal target pairs")
    for i, t in enumerate(targets):
        fields(t, "summer winter", "dry_rh")
        if t in targets[:i] or any(
            type(v) not in (int, float)
            or not cfg["heat_c"] < v < cfg["cool_c"]
            or round(v, 2) != v
            for v in (t["summer"], t["winter"])
        ):
            raise ValueError(
                "Distinct target pairs strictly inside the thermostat band required"
            )


def geometry(section, room, cfg, thermal, case):
    """Reverse the IFC survey rotation before intersecting on its native grid."""
    angle = section["output_rotation_deg"]
    grid = wall_cells.GRID

    def local(p):
        return sh.set_precision(affinity.rotate(p, -angle, origin=(0, 0)), grid)

    p = sh.orient_polygons(local(room["p"]))
    if not isinstance(p, sh.Polygon) or p.interiors:
        raise ValueError("Require a single thermal perimeter")
    wall = {w["guid"]: local(sh.from_wkt(w["wkt"])) for w in section["walls"]}
    e = thermal["envelope"]
    expected = thermal["cases"][case]
    glass = {g: 0 for g in wall}
    for op in e["openings"]:
        if op["guid"] in expected["openings"]:
            glass[op["wall"]] += (
                op["area_m2"]
                * cfg["window_fraction" if op["kind"] == "WINDOW" else "door_fraction"]
            )
    # Retain every material transition. Distribute equivalent glass by wall
    # contact, preserving area and azimuth without assuming a window shape.
    faces = {}
    for f in e["faces"]:
        guid = f["wall"]
        line = wall_cells.contact(wall[guid], p.boundary)
        if abs(line.length - f["contact_m"]) > 4 * grid or line.length <= grid:
            raise ValueError("Thermal wall contact changed " + guid)
        out = f["role"] == "exposed" or (
            f["role"] == "unresolved"
            and (case == "outdoors" or f["declared_external"] is True)
        )
        faces[guid] = (line, out, glass[guid] / line.length)
    edges = []
    ring = list(p.exterior.coords)
    for a, b in zip(ring, ring[1:]):
        side = sh.LineString([a, b])
        intervals = []
        for guid, (line, out, ratio) in faces.items():
            for piece in sh.get_parts(wall_cells.contact(line, side)):
                if piece.length <= grid:
                    continue
                x, y = sorted(
                    side.project(sh.Point(pt))
                    for pt in (piece.coords[0], piece.coords[-1])
                )
                intervals.append((x, y, guid))
        cursor = 0
        for x, y, guid in sorted(intervals):
            if abs(x - cursor) > grid:
                raise ValueError("Overlapping or missing thermal contact")
            _, out, ratio = faces[guid]

            def point(offset):
                return list(
                    affinity.rotate(
                        side.interpolate(offset), angle, origin=(0, 0)
                    ).coords[0]
                )

            edges.append(
                dict(a=point(x), b=point(y), out=out, glass=(y - x) * ratio, wall=guid)
            )
            cursor = y
        if abs(cursor - side.length) > grid:
            raise ValueError("Incomplete annual wall coverage")

    # Consolidate collinear wall fragments, including a split at ring start.
    def joins(u, v):
        return (
            u["wall"] == v["wall"]
            and abs(
                math.dist(u["a"], v["b"])
                - math.dist(u["a"], u["b"])
                - math.dist(v["a"], v["b"])
            )
            < 1e-10
        )

    merged = []
    for v in edges:
        if merged and joins(merged[-1], v):
            merged[-1].update(b=v["b"], glass=merged[-1]["glass"] + v["glass"])
        else:
            merged.append(dict(v))
    if merged and joins(merged[-1], merged[0]):
        start = merged.pop(0)
        merged[-1].update(b=start["b"], glass=merged[-1]["glass"] + start["glass"])
    energy.horizontal_faces(merged)
    if (
        abs(
            sum(math.dist(v["a"], v["b"]) for v in merged if v["out"])
            - expected["facade_m"]
        )
        > 4 * grid
        or abs(sum(v["glass"] for v in merged) - expected["glass_m2"]) > 1e-6
    ):
        raise ValueError("Annual exposure disagrees with room load case")
    return merged


def machine(chosen, unit, plan, items, condition):
    tag = chosen["unit"]
    fan = chosen["fan"]
    mark = fan["mark"] if isinstance(fan, dict) else fan
    drive = plan["fans"][mark]
    target = drive["q_m3h"]
    if (
        drive["unit"] != tag
        or abs(
            target - chosen["scheduled_m3h" if "scheduled_m3h" in chosen else "q_m3h"]
        )
        > 1e-5
        or unit["selection"] != chosen["selection"]
    ):
        raise ValueError("Annual equipment selection changed " + tag)
    if items is not None:
        ports = items[tag]["ports"]
        if sorted(v["direction"] for v in ports) != ["In", "Out"] or any(
            not v["connected"]
            or len(v["owners"]) != 1
            or not math.isfinite(v["flow"])
            or v["flow"] <= 0
            or abs(v["flow"] - target) > 0.001
            for v in ports
        ):
            raise ValueError("Check reopened two-port equipment duty " + tag)
    # Use the scheduled precision after matching both native ports. Preserve
    # inflow and outflow without introducing Revit display conversion drift.
    return dict(
        tag=tag,
        selection=unit["selection"],
        fan=mark,
        fan_w=drive[condition]["electric_w"],
        m3h=target,
        **{field: unit[field] for field in RATINGS.values() if field in unit},
    )


def inputs(data, plan, items, case):
    from . import room_layout, routed_condensate

    study = plan["room_layout"]
    spec = study["brief"]
    validate(spec)
    if case not in CASES:
        raise ValueError("Unknown annual boundary")
    zones, _ = room_layout.profiles(data, spec)
    sections = {
        c["id"]: s for s in data["enclosure_review"].values() for c in s["cells"]
    }
    cfg = spec["thermal"]
    s = spec["simulation"]
    prog = dict(basis="assumption", source=cfg["source"], rooms={}, uses={})
    rooms = []
    for i, (k, r) in enumerate(sorted(zones.items()), 1):
        use = spec["rooms"][k]["use"]
        task = spec["loads"][k]
        u = cfg["uses"][use]
        prog["uses"][use] = dict(
            u,
            outdoor=dict(
                method="Sum",
                lps_person=u["lps_person"],
                lps_m2=u["lps_m2"],
                fixed_lps=0,
                ach=0,
            ),
        )
        thermal = study["rooms"][k]["thermal"]
        if thermal != room_layout.requirement(spec, r)["thermal"]:
            raise ValueError("Annual room duty changed " + k)
        prog["rooms"][k] = dict(people=thermal["people"])
        edges = geometry(sections[r["id"]], r, cfg, thermal, case)
        a = r["p"].area
        row = study["issued"][k]
        (unit,) = [v for v in spec["units"] if v["selection"] == row["selection"]]
        machines = {"Local": machine(row, unit, plan, items, s["filter"])}
        ratings = s.get("humidity", {}).get("integrated_w", {})
        if unit["selection"] in ratings:
            machines["Local"]["reheat_w"] = ratings[unit["selection"]]
        if "plant" in row:
            for field, limit in row["plant"]["ratings"].items():
                machines["Local"][field] = min(machines["Local"][field], limit)
        if "ventilation" in row:
            for label, name in (("Outside", "intake"), ("Exhaust", "extract")):
                machines[label] = machine(
                    row["ventilation"][name],
                    spec["ventilation"][name],
                    plan,
                    items,
                    s["filter"],
                )
            q = machines["Outside"]["m3h"]
            if (
                abs(q - machines["Exhaust"]["m3h"]) > 1e-5
                or q + 1e-5 < thermal["outdoor"]["lps"] * 3.6
            ):
                raise ValueError("Annual outdoor imbalance " + k)
        for label in ("Local", "Outside"):
            if label in machines:
                routed_condensate.bind(machines[label], plan)
        rooms.append(
            dict(
                id=k,
                key=f"Z{i:04d}",
                kind=use,
                net_area_m2=a,
                sim_area_m2=a,
                z=r["z"],
                h=r["h"],
                base=bool(task["base_fraction"]),
                roof=bool(task["roof_fraction"]),
                edges=edges,
                glass_m2=thermal["cases"][case]["glass_m2"],
                machines=machines,
                paired="plant" in row,
            )
        )
    return rooms, dict(
        simulation=s,
        room_program=prog,
        loads=dict(
            cfg,
            rho=spec["limits"]["rho"],
            cp=spec["cp_j_kgk"],
            internal_w_m2=s["light_w_m2"] + s["equipment_w_m2"],
            latent_w_m2=0,
        ),
    )
