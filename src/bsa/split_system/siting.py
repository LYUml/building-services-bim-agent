"""Reconstruct one physical placement, score it and check relocation alternatives."""

import math

import numpy as np
import shapely as sh

from bsa.air_coverage import coverage, throw_grid as grid
from bsa.field import spaces
from bsa.roomair import air_path, thermal_loads
from bsa.unit_selection import winter
from bsa.unit_selection.capacity import choose

from . import terminal_catalogue as terminals
from . import geometry, joint, performance, reach, sound, transit
from .installation import installation


def row_score(regular, dirty, far, length, low=None):
    # When the project evaluates reduced speed, retain 20 of the original
    # 35 loaded-filter points and reserve 15 for the low-tap screen.
    distribution = 35 * dirty if low is None else 20 * dirty + 15 * low
    return (
        15 * regular
        + distribution
        + 15 * np.minimum(1, 1 / far)
        + 15 * np.maximum(0, 1 - length / 10)
    )


def noise_score(peak, limit):
    return 20 * min(1, max(0, (limit - peak) / 20))


def reduced_radius(fan, radii, cfg):
    """Preserve the rated-speed scenarios. Include both L network intersections when requested."""
    if not cfg.get("low_fan_network"):
        return min(radii)
    network = fan["low_fan"]
    if network["status"] != "modelled":
        raise ValueError("L operating point outside supported curves")
    return min(*radii, network["clean"]["t50_m"], network["loaded"]["t50_m"])


def _receiver_energy(xyz, prod, cfg, project):
    dist, levels = sound.contribution(
        xyz, prod["cooling_lwa"], project(xyz), cfg["directivity"]
    )
    if not len(dist) or float(dist.min()) < cfg["far_field_m"]:
        raise ValueError("Window receiver too close")
    return 10 ** (levels / 10)


def select(
    zone, b, slot, choice, scene, windows, *, energy=None, sight=None, trace=False
):
    key = zone["key"]
    load = scene["circuit_duty"] if "circuit_duty" in scene else thermal_loads.duty(zone, b)
    device = choose(load, b, zone)
    prod = performance.DATA["devices"][device[0]]
    if (choice["indoor"], choice["outdoor"]) != tuple(device[:2]):
        reason = winter.shortfall(b, zone, choice, load)
        if reason:
            raise ValueError(reason)
        raise ValueError("Equipment mismatch " + key)
    step, span, sense = choice["depth_m"], choice["span_m"], choice["sense"]
    cfg = b["split"]
    if "transit" in slot and (not transit.policy(cfg) or "survey" not in scene):
        raise ValueError("Missing IFC adjacent service study")
    if "window_head_study" in cfg and "survey" not in scene:
        raise ValueError("Window head study requires a complete facade survey")
    tolerance = cfg.get("setout_tolerance_m", 0.0)
    back = choice.get("setback_m", cfg["back_from_inner_face_m"])
    if cfg.get("survey_bays_only") and abs(round(step * 200) - step * 200) > 1e-6:
        raise ValueError("Use the 5 mm project setting grid " + key)
    if back not in slot.get("setbacks_m", [cfg["back_from_inner_face_m"]]):
        raise ValueError("Unavailable external platform " + key)
    slot = dict(slot, setback_m=back)
    if (
        type(sense) is not int
        or sense not in [-1, 1]
        or not any(
            span == v and lo + tolerance - 1e-7 <= step <= hi - tolerance + 1e-7
            for v, lo, hi in slot["depths"]
        )
    ):
        raise ValueError("Outside service bay " + key)
    coords = geometry.points(slot, step, span, sense)
    width = max(0.9, device[7] * 0.001 + 0.15)
    geometry.check_geometry(zone, scene, slot, coords, width, step)
    model = choice.get("terminal", "TMRA")
    details = air_path.performance(
        zone,
        b,
        device,
        coords,
        terminal=model,
        sight=sight,
        enclosure=scene.get("route_boundary"),
    )
    t = dict(
        key=key,
        room=zone["id"],
        indoor=device[0],
        outdoor=device[1],
        coords=coords,
        q_lps=device[5],
        diameter_mm=device[8],
        **load,
        **details,
    )
    route = dict(slot=slot, depth=step, sense=sense)
    job = installation(zone, t, slot, step, sense, b)
    j = key[1:]
    unit = job["units"]["O" + j]
    liquid = job["pipes"]["L" + j]
    length = math.dist(liquid["start"], liquid["end"])
    ref = performance.refrigerant(
        prod, length, length, unit["xyz"][2] - liquid["start"][2] + 0.045
    )
    drain = job["pipes"]["C" + j]
    if "survey" in scene:
        t["sleeve"] = scene["survey"].check(
            zone,
            slot,
            cfg,
            unit["size"],
            unit["xyz"][2],
            drain["end"][2],
            liquid["end"][2] + 0.06,
        )
    cd = performance.drainage(
        math.dist(drain["start"][:2], drain["end"][:2]),
        drain["start"][2] - drain["end"][2],
        load["latent_w"],
        b,
    )
    if drain["end"][2] - 0.06 < zone["z"] + b["limits"]["free_m"]:
        raise ValueError("No drain allowance " + key)
    network = reach.use_network(b)
    fan = performance.air(device, span, b, model=model, include_low=network)
    if not math.isclose(
        fan["path_pa"], t["external_pa"], abs_tol=0.0005
    ) or not math.isclose(fan["t50_m"], t["t50_m"], abs_tol=1e-5):
        raise ValueError("Inconsistent reference data " + key)
    p = spaces.polygon(zone)
    samples = grid(p) if sight is None else sight.points
    dirty = coverage(
        p,
        samples,
        coords[:2],
        [fan["dirty_t50_m"]],
        stable=bool(tolerance),
        sight=sight,
    )[0]
    clean, loaded, far = t["coverage"], dirty, t["max_distance_m"]
    low = None
    radii = [fan["t50_m"], fan["dirty_t50_m"]]
    if cfg.get("low_tap_reach"):
        taps = t["speed_checks"]
        if not tolerance or not taps or any("t50_m" not in trial for trial in taps):
            raise ValueError(
                "Low tap needs set-out tolerance and valid catalogue flows"
            )
        radii.append(reduced_radius(fan, [trial["t50_m"] for trial in taps], cfg))
    robust = t["geometry_screen"]
    if tolerance:
        trials = []
        for change in (-tolerance, 0.0, tolerance):
            actual = step + change
            point = geometry.points(slot, actual, span, sense)
            geometry.check_geometry(zone, scene, slot, point, width, actual)
            if "circuit_duty" in scene and not sh.covers(p, sh.Point(point[:2])):
                raise ValueError("Supply tolerance outside service sector")
            performance.refrigerant(
                prod, length + change, length + change, ref["lift_m"]
            )
            if (
                drain["end"][2] - 0.06 - change * cfg["drain_grade"]
                < zone["z"] + b["limits"]["free_m"]
            ):
                raise ValueError("Drain tolerance " + key)
            normal, restricted, *extra = coverage(
                p, samples, point[:2], radii, stable=True, sight=sight
            )
            dist = max(math.dist(pt, point[:2]) for pt in sh.get_coordinates(p))
            ratio = fan["t50_m"] / dist
            trials.append(
                dict(
                    **(dict(low=extra[0]) if extra else {}),
                    offset_m=change,
                    clean=normal,
                    loaded=restricted,
                    far_m=dist,
                    ratio=ratio,
                )
            )
        clean = min(z["clean"] for z in trials)
        loaded = min(z["loaded"] for z in trials)
        far = max(z["far_m"] for z in trials)
        limits = b["limits"]
        robust = clean >= limits["minimum_coverage"] and all(
            limits["min_t50_ratio"] <= v["ratio"] <= limits["max_t50_ratio"]
            for v in trials
        )
        route["stress"] = dict(
            trials=trials, clean=clean, loaded=loaded, far_m=far, passed=robust
        )
        if cfg.get("low_tap_reach"):
            low = min(v["low"] for v in trials)
            route["stress"].update(low=low, low_radius_m=radii[-1])
        t["stress"] = route["stress"]
    if network:
        t["low_duty"] = reach.duty(zone, coords, fan, b, sight)
    score = float(row_score(clean, loaded, far / fan["dirty_t50_m"], length, low))
    xyz = unit["xyz"]
    if energy is None:
        energy = _receiver_energy(xyz, prod, cfg, sound.receiver_field(windows, cfg))
    t.update(
        dirty_coverage=dirty,
        quality=score,
        services=dict(air=fan, refrigerant=ref, condensate=cd, outdoor_xyz=xyz),
    )
    ok = robust and fan["status"] == "pass" and cd["status"] == "pass"
    areas = dict(outdoor=sh.Polygon(job["reservation"]))
    band = (xyz[2] - unit["size"][2] / 2, xyz[2] + unit["size"][2] / 2)
    if "adjacent_service" in cfg or "circuit_duty" in scene:
        areas = transit.reservations(slot, job, step, span, width, tolerance)
        band = (
            min(band[0], zone["z"] + b["limits"]["free_m"]),
            max(band[1], zone["z"] + zone["h"]),
        )
    return dict(
        choice=choice,
        row=t,
        route=route,
        score=score,
        ok=ok,
        footprint=sh.union_all(list(areas.values()))
        if len(areas) > 1
        else areas["outdoor"],
        **(dict(reservations=areas) if trace else {}),
        z_band=band,
        energy=energy,
    )


def floor_result(items, b):
    if any(joint.overlap(u, v) for i, u in enumerate(items) for v in items[:i]):
        raise ValueError("Outdoor access or discharge overlap")
    peak = 10 * math.log10(np.sum([a["energy"] for a in items], axis=0).max())
    limit = b["split"]["window_dba"]
    failures = sum(not v["ok"] for v in items) + int(peak > limit)
    return dict(
        failed=failures,
        worst_dba=peak,
        quality=sum(q["score"] for q in items) / len(items) + noise_score(peak, limit),
    )


def retain(prior, zone, slots, scene, windows, b, group):
    """Recover physical coordinates. A regenerated station index is never an identity."""
    if prior["zone"]["floor"] != zone["floor"] or prior["zone"]["key"] != zone["key"]:
        raise ValueError("Source room or level mapping changed")
    old = prior["slot"]
    if abs(prior["zone"]["z"] + prior["zone"]["h"] - zone["z"] - zone["h"]) > 0.0002:
        prior["reason"] = "Installation elevation changed"
        return
    hits = [
        i
        for i, s in enumerate(slots)
        if all(math.dist(s[k], old[k]) < 1e-7 for k in ("anchor", "along"))
    ]
    if len(hits) != 1:
        prior["reason"] = "Prior station unavailable or ambiguous"
        return
    choice = dict(prior["choice"], mount=hits[0], setback_m=old["setback_m"])
    try:
        item = select(zone, b, slots[hits[0]], choice, scene, windows)
    except ValueError as e:
        prior["reason"] = str(e)
        return
    if not item["ok"]:
        prior["reason"] = "Prior selection failed room checks"
        return
    # A locally dominated candidate may be the best zero-move option.
    prior["candidate"] = choice
    group.append(dict(item, retained=True))
    if any(reach.priority(item)):
        prior["reason"] = (
            "Fixed flow review" if reach.misses(item) else "Low fan and filter review"
        )
        prior["duty_before"] = item["row"].get("low_duty")
        for model in terminals.models(b):
            if model == choice.get("terminal", "TMRA"):
                continue
            new = dict(choice, terminal=model)
            try:
                alt = select(zone, b, slots[hits[0]], new, scene, windows)
            except ValueError:
                continue
            if alt["ok"] and reach.priority(alt) < reach.priority(item):
                group.append(dict(alt, terminal_only=True))
