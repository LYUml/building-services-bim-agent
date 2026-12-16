"""Search the facade, depth, air axis and equipment as one physical design."""

import math
import numpy as np
import shapely as sh
from bsa.field import spaces
from bsa.roomair import design
from . import (
    facade,
    geometry,
    intake,
    performance,
    sound,
    joint,
    terminals,
    shadows,
    reach,
    transit,
)
from .installation import installation


grid = design.throw_grid


def coverage(p, points, src, radii, stable=False, *, sight=None):
    origin = np.broadcast_to(src, points.shape)
    near = np.sum((points - origin) ** 2, axis=1)
    if sight is None:
        visible = sh.covers(
            p.buffer(0.00001), sh.linestrings(np.stack([origin, points], axis=1))
        )
    else:
        if points is not sight.points or sight.room != p:
            raise ValueError("Mismatched visibility samples")
        visible = sight.visible(*src)
    if stable:
        # Round both independently to the same physical precision before the inclusive test.
        distance = np.rint(1e6 * np.sqrt(near))
        return [float((visible & (distance <= round(1e6 * r))).mean()) for r in radii]
    return [float((visible & (near <= r * r)).mean()) for r in radii]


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
    load = scene["circuit_duty"] if "circuit_duty" in scene else design.duty(zone, b)
    device = design.choose(load, b, zone)
    prod = performance.DATA["devices"][device[0]]
    if (choice["indoor"], choice["outdoor"]) != tuple(device[:2]):
        from . import winter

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
    details = design.performance(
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


def bounds(points, slot, offset, depths, radius, blocked=None):
    """Upper coverage along one rail. Each point yields one closed interval of depths."""
    tangent = np.asarray(slot["along"])
    delta = points - np.asarray(slot["anchor"])
    across = delta @ tangent - offset
    centre = delta @ [-tangent[1], tangent[0]]
    # Expand by floating-point tolerance only. The winning candidate still sees every ray.
    radicand = (radius + 1e-10) ** 2 - across**2
    ok = radicand >= 0
    half = np.sqrt(radicand[ok])
    enters = np.searchsorted(depths, centre[ok] - half, side="left")
    leaves = np.searchsorted(depths, centre[ok] + half, side="right")
    size = len(depths) + 1
    counts = np.bincount(enters, minlength=size) - np.bincount(leaves, minlength=size)
    if blocked is not None:
        ids, first, last = blocked
        within = ok[ids]
        keys = ids[within]
        half = np.sqrt(radicand[keys])
        lo = np.maximum(centre[keys] - half, first[within])
        hi = np.minimum(centre[keys] + half, last[within])
        mask = lo <= hi
        counts -= np.bincount(np.searchsorted(depths, lo[mask], "left"), minlength=size)
        counts += np.bincount(
            np.searchsorted(depths, hi[mask], "right"), minlength=size
        )
    return np.cumsum(counts)[:-1] / len(points)


def options(zone, slots, els, windows, b, *, survey=None, circuit=None):
    scene = geometry.geo(els)
    if survey is not None:
        scene["survey"] = survey
    if circuit is not None:
        from .parallel import bind

        bind(scene, zone, circuit, b)
    load = scene["circuit_duty"] if "circuit_duty" in scene else design.duty(zone, b)
    device = design.choose(load, b, zone)
    plans = {}
    errors = []
    for model in terminals.models(b):
        try:
            terminals.check(b, model, device, zone)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        for item in _options(zone, slots, scene, windows, b, model, device):
            # Keep one local candidate per rack and setback. Receiver power is
            # shared. Alternative interior paths may have different clearances.
            v = item["choice"]
            rack = v["mount"], v.get("setback_m")
            prev = plans.get(rack)
            if prev is None or reach.rank(item) > reach.rank(prev):
                plans[rack] = item
    if not plans:
        raise ValueError(
            "No feasible facade route " + zone["id"] + " " + ", ".join(errors)
        )
    return list(plans.values())


def _options(zone, slots, scene, windows, b, model, device):
    project = sound.receiver_field(windows, b["split"])
    prod = performance.DATA["devices"][device[0]]
    limit = b["limits"]
    p = spaces.polygon(zone)
    sight = design.SightGrid(p)
    pts = sight.points
    walls = shadows.blockers(p, pts)
    verts = sh.get_coordinates(p)
    width = max(0.9, device[7] * 0.001 + 0.15)
    fans = {}
    at_low = b["split"].get("low_tap_reach")
    network = reach.use_network(b)
    for s in {item[0] for slot in slots for item in slot["depths"]}:
        try:
            fan = performance.air(device, s, b, model=model, include_low=network)
            if at_low:
                checks = []
                for flow in b["cooling_speeds_lps"][device[0]]:
                    alt = list(device)
                    alt[5] = flow
                    checks.append(design.hydraulic(alt, s, b, terminal=model)["t50_m"])
                fan["low_radius_m"] = reduced_radius(fan, checks, b["split"])
                if network:
                    fan["fixed_radii"] = checks
                    l_fan = fan["low_fan"]
                    if l_fan["status"] == "modelled":
                        fan["l_radius_m"] = min(
                            l_fan[k]["t50_m"] for k in ("clean", "loaded")
                        )
            fans[s] = fan
        except ValueError:
            # A span outside a curve cannot rule out another span or model.
            continue
    plans = []
    safe = (
        scene.get("route_boundary", p)
        .difference(scene["inside"])
        .buffer(-max(0.51, width / 2) + 1e-6)
    )
    sh.prepare(safe)
    tolerance = b["split"].get("setout_tolerance_m", 0.0)
    for i, slot in enumerate(slots):
        backs = slot.get("setbacks_m", [b["split"]["back_from_inner_face_m"]])
        max_depth = math.inf
        if "survey" in scene:
            # Reject an impossible upper sleeve or condenser once, before
            # testing every span, sense, depth and terminal on that bay.
            backs = scene["survey"].racks(zone, slot, b["split"], prod, backs)
            if not backs:
                continue
            if "window_head_study" in b["split"]:
                max_depth = scene["survey"].max_depth(zone, slot, b["split"], width / 2)
        if "transit" in slot:
            cfg = b["split"]
            max_depth = min(
                max_depth,
                (zone["h"] - 0.35 - limit["free_m"]) / cfg["drain_grade"]
                + width / 2
                - cfg["air_break_m"],
            )
        candidates = []
        for span, low, high in slot["depths"]:
            if span not in fans:
                continue
            fan = fans[span]
            beginning = max(
                low + tolerance,
                prod["min_m"] + tolerance + width / 2 - max(backs) + 0.00001,
            )
            # Five-millimetre set-out increments. Avoid a candidate-by-grid distance matrix.
            depths = (
                np.arange(
                    math.ceil(beginning * 200 - 1e-7),
                    math.floor(min(high - tolerance, max_depth) * 200 + 1e-7) + 1,
                )
                / 200
            )
            if not len(depths):
                continue
            u, v = slot["along"]
            if (
                b["split"].get("survey_bays_only")
                or "transit" in slot
                or "circuit_duty" in scene
            ):
                candidates_ok = np.ones(len(depths), dtype=bool)
                for shift in (-tolerance, 0.0, tolerance):
                    axis = np.array(slot["anchor"]) + (depths + shift)[:, None] * [
                        -v,
                        u,
                    ]
                    for side in (-span / 2, 0.0, span / 2):
                        candidates_ok &= sh.contains_xy(
                            safe, *(axis + np.array([u, v]) * side).T
                        )
                depths = depths[candidates_ok]
                if not len(depths):
                    continue
            for sign in (-1, 1):
                side = sign * span / 2
                org = np.asarray(slot["anchor"]) + np.array([u, v]) * side
                candidate_depths = depths
                if "circuit_duty" in scene:
                    allowed = np.ones(len(depths), dtype=bool)
                    for delta in (-tolerance, 0.0, tolerance):
                        test = org + (depths + delta)[:, None] * [-v, u]
                        allowed &= sh.contains_xy(p, *test.T)
                    candidate_depths = depths[allowed]
                    if not len(candidate_depths):
                        continue
                sources = org + candidate_depths[:, None] * [-v, u]
                blocked = shadows.hidden(
                    walls,
                    pts,
                    org,
                    np.array([-v, u]),
                    candidate_depths[0] - tolerance,
                    candidate_depths[-1] + tolerance,
                )
                farthest = np.zeros(len(candidate_depths))
                nominal = np.ones(len(candidate_depths))
                loaded = np.ones(len(candidate_depths))
                reduced = np.ones(len(candidate_depths))
                fixed_errors = np.zeros(len(candidate_depths), dtype=int)
                duty = np.ones(len(candidate_depths))
                for delta in (-tolerance, 0.0, tolerance) if tolerance else (0.0,):
                    at = sources + np.array([-v, u]) * delta
                    for pt in verts:
                        farthest = np.maximum(farthest, np.hypot(*(at - pt).T))

                    def screen(tag):
                        radius = fan[tag] if isinstance(tag, str) else tag
                        if tolerance:
                            radius = (round(1e6 * radius) + 0.5) / 1e6
                        return bounds(
                            pts, slot, side, candidate_depths + delta, radius, blocked
                        )

                    nominal = np.minimum(nominal, screen("t50_m"))
                    loaded = np.minimum(loaded, screen("dirty_t50_m"))
                    if at_low:
                        reduced = np.minimum(reduced, screen("low_radius_m"))
                    if network:
                        # Optimistic bounds only. Never prune a passing placement
                        # on the strength of a higher-scoring failed one.
                        if "l_radius_m" in fan:
                            duty = np.minimum(duty, screen("l_radius_m"))
                        else:
                            duty.fill(0)
                        if delta == 0:
                            dist = np.zeros(len(candidate_depths))
                            for pt in verts:
                                dist = np.maximum(dist, np.hypot(*(at - pt).T))
                            for r in fan["fixed_radii"]:
                                fixed_errors += (
                                    (screen(r + 1e-6) < limit["minimum_coverage"])
                                    | (r / dist < limit["min_t50_ratio"] - 1e-9)
                                    | (r / dist > limit["max_t50_ratio"] + 1e-9)
                                )
                candidates.append(
                    [
                        candidate_depths,
                        np.full_like(candidate_depths, span),
                        np.full(len(candidate_depths), sign),
                        farthest,
                        np.full_like(candidate_depths, fan["t50_m"]),
                        np.full_like(candidate_depths, fan["dirty_t50_m"]),
                        nominal,
                        loaded,
                        reduced,
                        fixed_errors,
                        duty < limit["minimum_coverage"],
                    ]
                )
        if not candidates:
            continue
        (
            depth,
            span,
            sense,
            far,
            clean,
            dirty,
            nominal,
            loaded,
            reduced,
            missed,
            flagged,
        ) = map(np.concatenate, zip(*candidates, strict=True))
        upper = row_score(
            nominal,
            loaded,
            far / dirty,
            depth - width / 2 + b["split"]["back_from_inner_face_m"],
            reduced if at_low else None,
        )
        ok = (
            (nominal >= limit["minimum_coverage"])
            & (clean / far >= limit["min_t50_ratio"])
            & (clean / far <= limit["max_t50_ratio"])
        )
        # For a fixed bay the acoustic footprint depends only on the rack.
        # Try all approved setbacks. A deeper rack may enable a shorter indoor run.
        order = np.lexsort((-upper, flagged, missed, ~ok))
        for back in backs:
            best = None
            xyz = geometry.at(
                slot["anchor"], slot["along"], back + prod["size_mm"][1] / 2000
            )
            xyz.append(zone["z"] + zone["h"] - b["split"]["condenser_drop_m"])
            try:
                energy = _receiver_energy(xyz, prod, b["split"], project)
            except ValueError:
                continue
            penalty = 1.5 * (back - b["split"]["back_from_inner_face_m"])
            for k in order:
                optimistic = (
                    bool(ok[k]),
                    -int(missed[k]),
                    -int(flagged[k]),
                    upper[k] - penalty + 1e-9,
                )
                if best is not None and optimistic < (
                    reach.rank(best) if network else (best["ok"], 0, 0, best["score"])
                ):
                    break
                if depth[k] - width / 2 + back - tolerance < prod["min_m"] + 0.00001:
                    continue
                choice = dict(
                    key=zone["key"],
                    mount=i,
                    span_m=float(span[k]),
                    depth_m=float(depth[k]),
                    sense=int(sense[k]),
                    indoor=device[0],
                    outdoor=device[1],
                )
                if "setbacks_m" in slot:
                    choice["setback_m"] = back
                if model != "TMRA" or "terminal_models" in b["split"] or "ifc" in b:
                    choice["terminal"] = model
                try:
                    item = select(
                        zone,
                        b,
                        slot,
                        choice,
                        scene,
                        windows,
                        energy=energy,
                        sight=sight,
                    )
                except ValueError:
                    continue
                if best is None or (
                    reach.rank(item) > reach.rank(best)
                    if network
                    else (item["ok"], item["score"]) > (best["ok"], best["score"])
                ):
                    best = item
            if best is not None:
                plans.append(best)
    return plans


def optimize(groups, b):
    """Pareto-prune local alternatives then bound aggregate sound energy, never average dBA."""
    limit = b["split"]["window_dba"]
    count = len(groups)
    for group in groups:
        for item in group:
            item["priority"] = item["score"] / count - 200 * (not item["ok"])
        group.sort(
            key=lambda x: x["priority"]
            + noise_score(10 * math.log10(x["energy"].max()), limit),
            reverse=True,
        )
    remaining = [0.0] * (count + 1)
    minimum = [0.0] * (count + 1)
    for i in reversed(range(count)):
        remaining[i] = remaining[i + 1] + max(z["priority"] for z in groups[i])
        minimum[i] = minimum[i + 1] + np.min([z["energy"] for z in groups[i]], axis=0)
    # Compute a bound for a whole sibling set before visiting any children.
    # Only expand states that can improve the incumbent. Counting discarded
    # leaves as full states used to exhaust the budget on small residential jobs.
    energies = [np.stack([q["energy"] for q in group]) for group in groups]
    utilities = [np.asarray([q["priority"] for q in group]) for group in groups]
    best = -math.inf
    winners = []
    nodes = 0
    evaluated = 0
    complete = True

    def solve(depth, selected, load, score):
        nonlocal best, winners, nodes, evaluated, complete
        if nodes >= 350000:
            complete = False
            return
        nodes += 1
        next_load = load + energies[depth]
        trial = score + utilities[depth]
        # Optimistic independent lower envelopes per receiver are safe even
        # when no single remaining station attains every receiver minimum.
        peak = 10.0 * np.log10(np.max(next_load + minimum[depth + 1], axis=1))
        bounds = (
            trial
            + remaining[depth + 1]
            + np.clip(limit - peak, 0.0, 20.0)
            - 200 * (peak > limit)
        )
        evaluated += len(bounds)
        promising = np.flatnonzero(bounds > best + 1e-10)
        for j in promising[np.argsort(-bounds[promising], kind="stable")]:
            if not complete or bounds[j] <= best + 1e-10:
                break
            cand = groups[depth][j]
            if any(joint.overlap(cand, z) for z in selected):
                continue
            if depth + 1 == count:
                best = float(bounds[j])
                winners = selected + [cand]
                break
            solve(depth + 1, selected + [cand], next_load[j], trial[j])

    solve(0, [], 0.0, 0.0)
    if not winners:
        raise ValueError("No compatible set of outdoor placements")
    return winners, dict(
        states=nodes,
        evaluated=evaluated,
        search_complete=complete,
        stations=[len(g) for g in groups],
    )


def resolve(m, b, choices=None, *, wind_hours=None, prior=None):
    if prior is not None and (wind_hours is not None or choices is not None):
        raise ValueError("Revision requires independent re-selection")
    terminals.models(b)
    cfg = b["split"]
    if type(cfg.get("low_tap_reach", False)) is not bool:
        raise ValueError("low_tap_reach must be boolean")
    if type(cfg.get("low_fan_network", False)) is not bool or (
        cfg.get("low_fan_network") and not cfg.get("low_tap_reach")
    ):
        raise ValueError("low_fan_network requires low_tap_reach")
    if "low_fan" in b and b["low_fan"] != performance.LOW:
        raise ValueError("L curve differs from the pinned data")
    if cfg.get("low_tap_reach") and (
        not cfg.get("setout_tolerance_m")
        or not all(b.get("cooling_speeds_lps", {}).get(d[0]) for d in b["devices"])
    ):
        raise ValueError("Low tap requires flows and positive set-out tolerance")
    if "products" in b and b["products"] != performance.DATA:
        raise ValueError("Product reference differs from the pinned data")
    prepared = intake.intake(m, b)
    if "mounts" in m and any(
        prepared[k] != m.get(k) for k in ("zones", "mounts", "receivers")
    ):
        raise ValueError("Recompute the supplied facade grid from the survey")
    els = spaces.parse(m)
    survey = facade.Survey(els, m.get("facade_context"))
    zones = prepared["zones"]
    if prior is not None and {z["id"] for z in zones} != set(prior):
        raise ValueError("Revision requires the same set of source rooms")
    if "parallel_service" in cfg:
        from . import parallel

        if wind_hours is not None:
            raise ValueError(
                "Parallel circuits require a zone duty mask for each outdoor unit"
            )
        return parallel.solve(prepared, els, survey, b, choices, prior)
    if choices is not None and (
        not isinstance(choices, list)
        or len(choices) != len(zones)
        or {v["key"] for v in choices} != {z["key"] for z in zones}
    ):
        raise ValueError("Every room needs one selection")
    outcomes = {}
    selected = []
    combined = b["split"].get("all_storeys") and len({z["floor"] for z in zones}) > 1
    for floor, windows in prepared["receivers"].items():
        if not windows:
            raise ValueError("Noise receiver survey required")
        batch = zones if combined else [z for z in zones if z["floor"] == floor]
        if choices is None:
            groups = [
                options(
                    z,
                    prepared["mounts"][z["key"]],
                    els[z["floor"]],
                    windows,
                    b,
                    survey=survey,
                )
                for z in batch
            ]
            if prior is not None:
                from .revision import retain

                for z, group in zip(batch, groups, strict=True):
                    scene = dict(geometry.geo(els[z["floor"]]), survey=survey)
                    retain(
                        prior[z["id"]],
                        z,
                        prepared["mounts"][z["key"]],
                        scene,
                        windows,
                        b,
                        group,
                    )
            if "balanced_ventilation" in cfg and wind_hours is None:
                from . import outdoor_fit

                current, work = outdoor_fit.choose(
                    prepared, b, groups, preserve=prior is not None
                )
            elif prior is not None:
                current, work = joint.choose(groups, cfg["window_dba"], preserve=True)
            elif wind_hours is not None:
                for z, group in zip(batch, groups, strict=True):
                    for item in group:
                        item["component_hours"] = wind_hours(
                            z["key"], item["route"]["slot"]["along"]
                        )
                    group[:] = [
                        item for item in group if item["component_hours"] is not None
                    ]
                current, work = joint.choose(
                    groups, b["split"]["window_dba"], minimize_wind=True
                )
            elif "ifc_scope" in m and all(any(c["ok"] for c in g) for g in groups):
                current, work = joint.choose(
                    groups, cfg["window_dba"], protect_flow=True
                )
            elif combined or (
                "station_pitch_mm" in cfg
                and all(any(c["ok"] for c in g) for g in groups)
            ):
                current, work = joint.choose(groups, b["split"]["window_dba"])
            else:
                current, work = optimize(groups, b)
        else:
            current = []
            scenes = {
                k: dict(geometry.geo(els[k]), survey=survey)
                for k in {z["floor"] for z in batch}
            }
            for z in batch:
                v = next(q for q in choices if q["key"] == z["key"])
                slots = prepared["mounts"][z["key"]]
                if type(v["mount"]) is not int or not 0 <= v["mount"] < len(slots):
                    raise ValueError("Unknown mount " + z["key"])
                current.append(
                    select(z, b, slots[v["mount"]], v, scenes[z["floor"]], windows)
                )
            work = dict(supplied=True)
        outcomes[floor] = dict(**floor_result(current, b), **work)
        if combined:
            outcomes[floor]["source_levels"] = list(
                dict.fromkeys(z["floor"] for z in batch)
            )
        selected.extend(current)
    return (
        [s["choice"] for s in selected],
        [s["row"] for s in selected],
        {s["row"]["key"]: s["route"] for s in selected},
        outcomes,
    )


def plan(m, b, hashes, *, prior=None, ventilation=None):
    from . import indoor_height

    choices, rows, routes, outcomes = resolve(m, b, prior=prior)
    review = {}
    regions = m["zones"]
    if "parallel_service" in b["split"]:
        from . import parallel

        regions = [part["zone"] for part in parallel.mapping(m["zones"], b, choices)]
        review["service_zones"] = {t["key"]: t["zone_key"] for t in rows}
    review["indoor_height"] = indoor_height.study(m, b, regions, rows)
    if "balanced_ventilation" in b["split"]:
        from . import outdoor_air

        review["balanced_ventilation"] = outdoor_air.plan(
            m, b, regions, rows, routes, prior=ventilation
        )
    if "ifc_scope" in m or any(
        c.get("terminal") in ("TMS24", "OMNI24") for c in choices
    ):
        review["outlet_review"] = reach.study(
            regions, rows, b, network=reach.use_network(b)
        )
    return dict(
        **review,
        building=m["building"],
        input_sha256=hashes,
        construction_approved=False,
        choices=choices,
        rooms=rows,
        floors=outcomes,
        review=[
            "Confirm receiver provision, structural supports, refrigerant safety, fan operation and occupied-zone measurements"
        ],
    )
