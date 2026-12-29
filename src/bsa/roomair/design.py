"""Coupled sensible/latent load, catalogue, spatial, pressure and throw checks."""

import json
import math
from pathlib import Path
from functools import lru_cache
import numpy as np
import shapely as sh
from fluids.numerics import interp
from bsa.field import spaces
from bsa.field.design import files
from .survey import prepare, flatten
from . import capacity


def duty(r, b, *, central_outdoor=False):
    params = b["loads"]
    a = r["net_area_m2"]
    gl = r["glass_m2"]
    ua = (
        (r["h"] * r["facade_m"] - gl) * params["wall"]
        + gl * params["glass"]
        + a * (r["base"] * params["base"] + r["roof"] * params["roof"])
    )
    m = a * r["h"] * params["ach"] * params["rho"] / 3600
    ua += m * params["cp"]
    sens = (
        ua * (params["hot_c"] - params["cool_c"])
        + a * params["internal_w_m2"]
        + gl * params["solar_glass_w_m2"]
    )
    wet = a * params["latent_w_m2"] + m * params["latent_heat"] * params["delta_w"]
    heat = ua * (sizing_heat(r, b) - params["cold_c"])
    evidence = {}
    if "room_program" in b:
        from .program import design_gains, requirements

        if central_outdoor:
            gains = requirements(r, b, central=True)
            sens += gains["sensible_w"]
            wet += gains["latent_w"]
        else:
            gains = design_gains(r, b)
            sens += gains["sensible_w"] + gains["outdoor_sensible_w"]
            wet += gains["latent_w"] + gains["outdoor_latent_w"]
            heat += gains["outdoor_heating_w"]
        evidence["program"] = gains
    if min(sens, wet, heat) <= 0 or not math.isfinite(sens + wet + heat):
        raise ValueError("Invalid project conditions")
    return dict(
        sensible_w=sens, latent_w=wet, cooling_w=sens + wet, heating_w=heat, **evidence
    )


def heating(room, b):
    if "_room_heat_c" in b:
        return b["_room_heat_c"].get(room["key"], b["loads"]["heat_c"])
    return b["loads"]["heat_c"]


def sizing_heat(room, b):
    occupied = heating(room, b)
    return max(occupied, b.get("_preheat", {}).get(room.get("key"), occupied))


def choose(load, b, room=None):
    from bsa.split_system import winter

    return capacity.select(
        capacity.targets(load, b["loads"]["margin"]),
        b["devices"],
        temperatures=winter.conditions(b, room),
    )


def diffuser(q_lps, mm, table):
    cfm = q_lps / 0.4719474432
    curve = table[str(mm)]
    flow, reach, dp = zip(*curve, strict=True)
    if not 0 < flow[0] <= cfm <= flow[-1] or any(
        y <= x for x, y in zip(flow, flow[1:])
    ):
        raise ValueError("Throw outside catalogue")
    return interp(cfm, flow, reach) * 0.3048, interp(cfm, flow, dp) * 249.08891


def hydraulic(device, span, b, *, terminal="TMRA"):
    return hydraulic_path(device, span - 0.52 - 0.9, b, terminal=terminal)


def hydraulic_path(device, length, b, *, terminal="TMRA"):
    """Use the complete clear duct length of both legs of a room circuit."""
    limits = b["limits"]
    q = device[5]
    d = device[8] * 0.001
    table = b["tmra"]
    if b.get("split"):
        # One product row for duty point, pressure and throw at both filter states.
        from bsa.split_system.terminals import rows

        table = {
            str(device[8]): [[v[0], v[3], v[4]] for v in rows(terminal, device[8])]
        }
    elif terminal != "TMRA":
        raise ValueError("Alternative terminal requires a split-system brief")
    t50, terminal_pa = diffuser(q, device[8], table)
    v = q * 0.001 / (math.pi * d * d / 4)
    pressure = (
        (limits["friction_factor"] * length / d + limits["k"])
        * 0.5
        * b["loads"]["rho"]
        * v**2
        + terminal_pa
        + limits["return_pa"]
    )
    if (
        min(t50, pressure) > 0
        and pressure <= device[6]
        and v <= limits["maximum_speed"]
        and length >= 0.29
    ):
        return dict(
            t50_m=t50,
            terminal_pa=terminal_pa,
            external_pa=pressure,
            spare_pa=device[6] - pressure,
            velocity_ms=v,
            duct_m=length,
        )
    raise ValueError("Duct, fan or clearance out of range")


def positions(p, radius, span):
    # Screen a complete service strip including the access envelope on both sides.
    a, b, c, d = p.bounds
    step = max(0.18, max(c - a, d - b) / 39)
    x, y = np.meshgrid(np.arange(a, c, step), np.arange(b, d, step))
    mid = spaces.seed(p)
    x = np.r_[x.ravel(), p.centroid.x, mid.x]
    y = np.r_[y.ravel(), p.centroid.y, mid.y]
    room = p.buffer(-radius, quad_segs=12)
    sh.prepare(room)
    ok = sh.contains_xy(room, x, y)
    x = x[ok]
    y = y[ok]
    if not len(x):
        return
    length, width, ux, uy = spaces.frame(p)
    theta = math.atan2(uy, ux)
    verts = sh.get_coordinates(p)
    for j in range(16):
        w = theta + j * math.pi / 8
        u, v = math.cos(w), math.sin(w)
        a = x - u * span
        b = y - v * span
        valid = sh.contains_xy(room, a, b)
        if not valid.any():
            continue
        sx, sy, rx, ry = x[valid], y[valid], a[valid], b[valid]
        far = np.maximum.reduce([np.hypot(sx - px, sy - py) for px, py in verts])
        score = far + 0.08 * np.hypot(sx - p.centroid.x, sy - p.centroid.y)
        for i in np.argsort(score, kind="stable")[:16]:
            route = sh.LineString([(sx[i], sy[i]), (rx[i], ry[i])])
            if not room.covers(route):
                continue
            yield (
                float(score[i]),
                [float(round(t, 6)) for t in (sx[i], sy[i], rx[i], ry[i])],
            )
            break


def throw_grid(p):
    a, bottom, x, y = p.bounds
    u, v = np.meshgrid(np.arange(a + 0.06, x, 0.12), np.arange(bottom + 0.06, y, 0.12))
    pts = np.column_stack([u.ravel(), v.ravel()])
    return pts[sh.contains_xy(p, *pts.T)]


class SightGrid:
    """Reuse a room's sight lines across fan speeds and exterior setbacks."""

    def __init__(self, p, *, points=None):
        self.room = p
        self.points = pts = (
            throw_grid(p) if points is None else np.array(points, copy=True)
        )
        pts.setflags(write=False)
        convex = p.equals(p.convex_hull)
        sight = p.buffer(0.00001)
        sh.prepare(sight)

        @lru_cache(maxsize=24)
        def visible(x, y):
            if points is None and convex and sh.contains_xy(p, x, y):
                mask = np.ones(len(pts), dtype=bool)
            else:
                origins = np.broadcast_to([x, y], pts.shape)
                mask = sh.covers(
                    sight, sh.linestrings(np.stack([origins, pts], axis=1))
                )
            mask.setflags(write=False)
            return mask

        self.visible = visible


def performance(r, b, device, coords, *, terminal="TMRA", sight=None, enclosure=None):
    if b.get("split"):
        from bsa.split_system.terminals import check

        check(b, terminal, device, r)
    p = spaces.polygon(r)
    walls = enclosure if enclosure is not None else p
    sx, sy, rx, ry = coords
    line = sh.LineString([(sx, sy), (rx, ry)])
    clearance = max(0.51, b["limits"]["terminal_wall_m"], device[7] / 2000 + 0.075)
    if not 1.72 - 1e-5 <= line.length <= 2.32 + 1e-5 or not walls.covers(
        line.buffer(clearance)
    ):
        raise ValueError("Room service envelope " + r["id"])
    if enclosure is not None and not p.covers(sh.Point(sx, sy)):
        raise ValueError("Supply outside service sector")
    if r["h"] - 0.44 < b["limits"]["free_m"] - 1e-6:
        raise ValueError("Clear height")
    h = hydraulic(device, line.length, b, terminal=terminal)
    t50 = h["t50_m"]
    c = sh.Point(sx, sy)
    far = max(math.dist((sx, sy), pt) for pt in sh.get_coordinates(p))
    near = c.distance(walls.boundary)
    # Intersect in plan and exclude points behind recesses. This is not ADPI.
    if sight is None:
        sight = SightGrid(p)
    elif sight.room != p:
        raise ValueError("Sight grid belongs to a different room")
    pts = sight.points
    visible = sight.visible(sx, sy)
    distance = np.hypot(pts[:, 0] - sx, pts[:, 1] - sy)
    cover = float(np.mean(visible & (distance <= t50)))
    ratio = t50 / far
    limits = b["limits"]
    passed = (
        limits["min_t50_ratio"] <= ratio <= limits["max_t50_ratio"]
        and cover >= limits["minimum_coverage"]
    )
    taps = []
    for q in b.get("cooling_speeds_lps", {}).get(device[0], []):
        candidate = list(device)
        candidate[5] = q
        try:
            reading = hydraulic(candidate, line.length, b, terminal=terminal)
        except (ValueError, KeyError):
            taps.append(dict(q_lps=q, status="review"))
            continue
        radius = reading["t50_m"]
        fraction = float(np.mean(visible & (distance <= radius)))
        ok = (
            limits["min_t50_ratio"] <= radius / far <= limits["max_t50_ratio"]
            and fraction >= limits["minimum_coverage"]
        )
        taps.append(
            dict(q_lps=q, coverage=fraction, status="pass" if ok else "fail", **reading)
        )
    return dict(
        **h,
        **(dict(terminal=terminal) if terminal != "TMRA" else {}),
        speed_checks=taps,
        max_distance_m=far,
        nearest_wall_m=near,
        throw_ratio=ratio,
        coverage=cover,
        shadow_fraction=1 - float(np.mean(visible)),
        geometry_screen=passed,
    )


def solve(r, b, obstacles=()):
    load = duty(r, b)
    device = choose(load, b, r)
    p = spaces.polygon(r)
    # Ceiling-level columns or wall offsets can cut through a survey room.
    low = r["z"] + r["h"] - 0.44
    keepouts = [
        e
        for e in obstacles
        if e["kind"] in {"WALL", "COLUMN", "WINDOW", "DOOR", "ENTRANCE_DOOR", "WALL_VOID"}
        and e["z"] + e["h"] > low
        and e["z"] < low + 0.44
        and e["p"].intersection(p).area > 1e-6
    ]
    free = p.difference(sh.union_all([e["p"] for e in keepouts])) if keepouts else p
    if free.is_empty or free.area < 1:
        raise ValueError("No free ceiling area")
    plans = []
    for span in (1.72, 1.94, 2.20):
        for cost, coords in sorted(
            positions(
                free,
                max(0.51, b["limits"]["terminal_wall_m"], device[7] / 2000 + 0.075)
                + 0.012,
                span,
            )
        )[:3]:
            result = performance(r, b, device, coords)
            score = (
                cost
                + 0.25 * span
                + 8 * (1 - result["coverage"])
                + 5 * (not result["geometry_screen"])
                + sum(
                    0.25 * (q["status"] != "pass") + 0.5 * (1 - q.get("coverage", 0))
                    for q in result["speed_checks"]
                )
            )
            plans.append(dict(score=score, coords=coords, **result))
    if not plans:
        raise ValueError("No valid installation strip")
    plans.sort(key=lambda v: v["score"])
    return dict(
        key=r["key"],
        room=r["id"],
        indoor=device[0],
        outdoor=device[1],
        q_lps=device[5],
        diameter_mm=device[8],
        **load,
        **plans[0],
        alternatives=plans[1:3],
        avoided_obstacles=sorted(t["id"] for t in keepouts),
    )


def validate(b):
    from bsa.split_system import winter
    from .energy import zone_steps
    from .electricity import validate as validate_electricity

    zone_steps(b)
    winter.validate(b)
    validate_electricity(b.get("simulation", {}))
    if "sanitary_exhaust" in (b.get("split") or {}):
        from bsa.split_system import sanitary

        sanitary.validate(b)
    if "balanced_ventilation" in (b.get("split") or {}):
        from bsa.split_system import outdoor_air

        outdoor_air.parameters(b)
    if "operating_hours" in b.get("simulation", {}):
        from .program import validate_hours

        validate_hours(b["simulation"])
        if "room_program" not in b:
            raise ValueError(
                "Scheduled outdoor air requires an explicit room programme"
            )
    if "_ventilation_pa" in b:
        raise ValueError("Fan pressure decisions belong to the verified plan")
    if "_room_heat_c" in b or "_preheat" in b:
        raise ValueError("Heating decisions belong to the verified plan")
    if "control_study" in b:
        from .controls import validate

        validate(b)
    if "room_program" in b:
        gains = b["simulation"]["light_w_m2"] + b["simulation"]["equipment_w_m2"]
        if (
            not math.isclose(b["loads"]["internal_w_m2"], gains)
            or b["loads"]["latent_w_m2"] != 0
        ):
            raise ValueError(
                "Use only lights and equipment in internal_w_m2 and zero latent_w_m2 with explicit people"
            )
    for row in b["devices"]:
        if not all(math.isfinite(v) and v > 0 for v in row[2:]) or row[2] <= row[3]:
            raise ValueError("Invalid catalogue duties")
    if not b["references"].get("units") or not b["references"].get("supply"):
        raise ValueError("Missing source")
    if len({r[0] for r in b["devices"]}) != len(b["devices"]) or not b["devices"]:
        raise ValueError("Duplicate or missing equipment")
    for table in b["tmra"].values():
        if len(table) < 2 or any(
            len(row) != 3 or not all(math.isfinite(x) and x > 0 for x in row)
            for row in table
        ):
            raise ValueError("Invalid throw data")
    if (
        type(b["loads"]["margin"]) not in (int, float)
        or not math.isfinite(b["loads"]["margin"])
        or b["loads"]["margin"] < 1
        or b["loads"]["cool_c"] <= b["loads"]["heat_c"]
    ):
        raise ValueError("Check load criteria")


def plan(m, b, hashes):
    validate(b)
    if b.get("split"):
        from bsa.split_system.layout import plan as plan_split

        return plan_split(m, b, hashes)
    levels = prepare(m, b)
    rows = []
    obstacles = spaces.parse(m)
    for r in flatten(levels):
        try:
            rows.append(solve(r, b, obstacles[r["floor"]]))
        except ValueError as exc:
            raise ValueError(r["id"] + " / " + str(exc)) from exc
    return dict(
        building=m["building"],
        input_sha256=hashes,
        rooms=rows,
        review=[
            "Outdoor siting, refrigerant safety and drainage",
            "Check throw at heating, low speed and nonisothermal conditions",
            "Confirm fan curves, access, acoustics and envelope on site",
        ],
        construction_approved=False,
    )


def check_scope(m, b, hashes):
    evidence = m.get("ifc_scope")
    if "scope" not in b.get("ifc", {}) and evidence is None:
        return
    if (
        not evidence
        or "scope" not in b.get("ifc", {})
        or evidence.get("issues") != []
        or evidence.get("brief_sha256") != hashes[1]
        or evidence.get("ifc_sha256") != m.get("ifc_sha256")
        or sorted(
            r["id"] for r in evidence["rooms"].values() if r["status"] == "selected"
        )
        != m["scope_ids"]
    ):
        raise ValueError(
            "Rebuild the named room scope from the original IFC and current brief"
        )


def run(model, brief, out, *, revise_from=None, weather=None):
    if Path(model).suffix.lower() == ".ifc":
        from bsa.split_system.ifc_survey import dispatch

        def shared():
            from bsa.plant import banks

            if revise_from:
                raise ValueError(
                    "Use issue-room-air with the prior shared issue for a change"
                )
            return banks.run(model, brief, out, weather=weather)

        return dispatch(
            "design",
            model,
            brief,
            out,
            lambda prepared: run(
                prepared, brief, out, revise_from=revise_from, weather=weather
            ),
            shared=shared if weather is not None else None,
        )
    (m, b), hashes, dest = files(model, brief, out)
    check_scope(m, b, hashes)
    from bsa.split_system import winter_weather

    if winter_weather.requested(b):
        from bsa import workspace

        if not weather or not workspace.allowed(weather):
            raise ValueError("Supply project --weather for winter selection")
        b = winter_weather.prepare(b, weather)
    if revise_from:
        from bsa.split_system import revision

        result = revision.plan(m, b, hashes, revision.snapshot(revise_from, dest))
    else:
        result = plan(m, b, hashes)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("x", encoding="utf8") as f:
        json.dump(result, f, allow_nan=False)
    return dict(
        rooms=len(set(result["service_zones"].values()))
        if "service_zones" in result
        else len(result["rooms"]),
        **(dict(circuits=len(result["rooms"])) if "service_zones" in result else {}),
        plan=str(dest),
        **(
            dict(indoor_height=result["indoor_height"]["status"],
                 height_failures=sorted(k for k, v in result["indoor_height"]["circuits"].items()
                                        if v["status"] == "fail"))
            if "indoor_height" in result else {}
        ),
        **({"revision": result["revision"]} if revise_from else {}),
        coverage_review=[r["key"] for r in result["rooms"] if not r["geometry_screen"]],
        construction_approved=False,
    )
