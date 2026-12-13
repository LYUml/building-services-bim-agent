"""Search the facade, depth, air axis and equipment as one physical design."""

import math
import numpy as np
import shapely as sh
from bsa.field import spaces
from bsa.roomair import design
from . import geometry, intake, performance, sound
from .installation import installation


def grid(p):
    a, b, c, d = p.bounds
    x, y = np.meshgrid(np.arange(a + 0.06, c, 0.12), np.arange(b + 0.06, d, 0.12))
    points = np.column_stack([x.ravel(), y.ravel()])
    return points[sh.contains_xy(p, *points.T)]


def coverage(p, points, src, radii):
    origin = np.broadcast_to(src, points.shape)
    near = np.sum((points - origin) ** 2, axis=1)
    visible = sh.covers(
        p.buffer(0.00001), sh.linestrings(np.stack([origin, points], axis=1))
    )
    return [float((visible & (near <= r * r)).mean()) for r in radii]


def row_score(regular, dirty, far, length):
    return (
        15 * regular
        + 35 * dirty
        + 15 * np.minimum(1, 1 / far)
        + 15 * np.maximum(0, 1 - length / 10)
    )


def noise_score(peak, limit):
    return 20 * min(1, max(0, (limit - peak) / 20))


def select(zone, b, slot, choice, scene, windows):
    key = zone["key"]
    load = design.duty(zone, b)
    device = design.choose(load, b)
    prod = performance.DATA["devices"][device[0]]
    if (choice["indoor"], choice["outdoor"]) != tuple(device[:2]):
        raise ValueError("Equipment mismatch " + key)
    step, span, sense = choice["depth_m"], choice["span_m"], choice["sense"]
    if (
        type(sense) is not int
        or sense not in [-1, 1]
        or not any(
            span == v and lo - 1e-7 <= step <= hi + 1e-7 for v, lo, hi in slot["depths"]
        )
    ):
        raise ValueError("Outside service bay " + key)
    coords = geometry.points(slot, step, span, sense)
    width = max(0.9, device[7] * 0.001 + 0.15)
    geometry.check_geometry(zone, scene, slot, coords, width, step)
    details = design.performance(zone, b, device, coords)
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
    cd = performance.drainage(
        math.dist(drain["start"][:2], drain["end"][:2]),
        drain["start"][2] - drain["end"][2],
        load["latent_w"],
        b,
    )
    if drain["end"][2] - 0.06 < zone["z"] + b["limits"]["free_m"]:
        raise ValueError("No drain allowance " + key)
    fan = performance.air(device, span, b)
    if not math.isclose(
        fan["path_pa"], t["external_pa"], abs_tol=0.0005
    ) or not math.isclose(fan["t50_m"], t["t50_m"], abs_tol=1e-5):
        raise ValueError("Inconsistent reference data " + key)
    p = spaces.polygon(zone)
    dirty = coverage(p, grid(p), coords[:2], [fan["dirty_t50_m"]])[0]
    score = float(
        row_score(
            t["coverage"], dirty, t["max_distance_m"] / fan["dirty_t50_m"], length
        )
    )
    xyz = unit["xyz"]
    dist, levels = sound.contribution(
        xyz, prod["cooling_lwa"], [w["xyz"] for w in windows], b["split"]["directivity"]
    )
    if not len(dist) or float(dist.min()) < b["split"]["far_field_m"]:
        raise ValueError("Window receiver too close")
    t.update(
        dirty_coverage=dirty,
        quality=score,
        services=dict(air=fan, refrigerant=ref, condensate=cd, outdoor_xyz=xyz),
    )
    ok = t["geometry_screen"] and fan["status"] == "pass" and cd["status"] == "pass"
    return dict(
        choice=choice,
        row=t,
        route=route,
        score=score,
        ok=ok,
        footprint=sh.Polygon(job["reservation"]),
        energy=10 ** (levels / 10),
    )


def floor_result(items, b):
    if any(
        u["footprint"].intersects(v["footprint"])
        for i, u in enumerate(items)
        for v in items[:i]
    ):
        raise ValueError("Outdoor access or discharge overlap")
    peak = 10 * math.log10(np.sum([a["energy"] for a in items], axis=0).max())
    limit = b["split"]["window_dba"]
    failures = sum(not v["ok"] for v in items) + int(peak > limit)
    return dict(
        failed=failures,
        worst_dba=peak,
        quality=sum(q["score"] for q in items) / len(items) + noise_score(peak, limit),
    )


def bounds(points, slot, offset, depths, radius):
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
    return np.cumsum(
        np.bincount(enters, minlength=size) - np.bincount(leaves, minlength=size)
    )[:-1] / len(points)


def options(zone, slots, els, windows, b):
    scene = geometry.geo(els)
    device = design.choose(design.duty(zone, b), b)
    prod = performance.DATA["devices"][device[0]]
    limit = b["limits"]
    p = spaces.polygon(zone)
    pts = grid(p)
    verts = sh.get_coordinates(p)
    width = max(0.9, device[7] * 0.001 + 0.15)
    fans = {
        s: performance.air(device, s, b)
        for s in {item[0] for slot in slots for item in slot["depths"]}
    }
    plans = []
    for i, slot in enumerate(slots):
        candidates = []
        for span, low, high in slot["depths"]:
            fan = fans[span]
            beginning = max(
                low,
                prod["min_m"]
                + width / 2
                - b["split"]["back_from_inner_face_m"]
                + 0.00001,
            )
            # Five-millimetre set-out increments. Avoid a candidate-by-grid distance matrix.
            depths = (
                np.arange(math.ceil(beginning * 200 - 1e-7), round(high * 200) + 1)
                / 200
            )
            if not len(depths):
                continue
            u, v = slot["along"]
            for sign in (-1, 1):
                side = sign * span / 2
                org = np.asarray(slot["anchor"]) + np.array([u, v]) * side
                sources = org + depths[:, None] * [-v, u]
                farthest = np.zeros(len(depths))
                for pt in verts:
                    farthest = np.maximum(farthest, np.hypot(*(sources - pt).T))
                nominal, loaded = [
                    bounds(pts, slot, side, depths, fan[k])
                    for k in ("t50_m", "dirty_t50_m")
                ]
                candidates.append(
                    [
                        depths,
                        np.full_like(depths, span),
                        np.full(len(depths), sign),
                        farthest,
                        np.full_like(depths, fan["t50_m"]),
                        np.full_like(depths, fan["dirty_t50_m"]),
                        nominal,
                        loaded,
                    ]
                )
        if not candidates:
            continue
        depth, span, sense, far, clean, dirty, nominal, loaded = map(
            np.concatenate, zip(*candidates, strict=True)
        )
        upper = row_score(
            nominal,
            loaded,
            far / dirty,
            depth - width / 2 + b["split"]["back_from_inner_face_m"],
        )
        ok = (
            (nominal >= limit["minimum_coverage"])
            & (clean / far >= limit["min_t50_ratio"])
            & (clean / far <= limit["max_t50_ratio"])
        )
        best = None
        for k in np.argsort(-upper - 100 * ok, kind="stable"):
            if best is not None and (bool(ok[k]), upper[k] + 1e-9) < (
                best["ok"],
                best["score"],
            ):
                break
            choice = dict(
                key=zone["key"],
                mount=i,
                span_m=float(span[k]),
                depth_m=float(depth[k]),
                sense=int(sense[k]),
                indoor=device[0],
                outdoor=device[1],
            )
            try:
                item = select(zone, b, slot, choice, scene, windows)
            except ValueError:
                continue
            if best is None or (item["ok"], item["score"]) > (
                best["ok"],
                best["score"],
            ):
                best = item
        if best is not None:
            plans.append(best)
    if not plans:
        raise ValueError("No feasible facade route " + zone["id"])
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
    best = -math.inf
    winners = []
    nodes = 0

    def solve(depth, selected, load, score):
        nonlocal best, winners, nodes
        nodes += 1
        if nodes > 350000:
            return
        peak = 10 * math.log10((load + minimum[depth]).max())
        ceiling = (
            score + remaining[depth] + noise_score(peak, limit) - 200 * (peak > limit)
        )
        if ceiling <= best + 1e-10:
            return
        if depth == count:
            best = ceiling
            winners = selected
            return
        for cand in groups[depth]:
            if nodes > 350000:
                break
            if any(cand["footprint"].intersects(z["footprint"]) for z in selected):
                continue
            solve(
                depth + 1,
                selected + [cand],
                load + cand["energy"],
                score + cand["priority"],
            )

    solve(0, [], 0.0, 0.0)
    if not winners:
        raise ValueError("No compatible set of outdoor placements")
    return winners, dict(
        states=nodes, search_complete=nodes <= 350000, stations=[len(g) for g in groups]
    )


def resolve(m, b, choices=None):
    if "products" in b and b["products"] != performance.DATA:
        raise ValueError("Product reference differs from the pinned data")
    prepared = intake.intake(m, b)
    if "mounts" in m and any(
        prepared[k] != m.get(k) for k in ("zones", "mounts", "receivers")
    ):
        raise ValueError("Recompute the supplied facade grid from the survey")
    els = spaces.parse(m)
    zones = prepared["zones"]
    if choices is not None and (
        not isinstance(choices, list)
        or len(choices) != len(zones)
        or {v["key"] for v in choices} != {z["key"] for z in zones}
    ):
        raise ValueError("Every room needs one selection")
    outcomes = {}
    selected = []
    for floor, windows in prepared["receivers"].items():
        if not windows:
            raise ValueError("Noise receiver survey required")
        batch = [z for z in zones if z["floor"] == floor]
        if choices is None:
            groups = [
                options(z, prepared["mounts"][z["key"]], els[floor], windows, b)
                for z in batch
            ]
            current, work = optimize(groups, b)
        else:
            current = []
            scene = geometry.geo(els[floor])
            for z in batch:
                v = next(q for q in choices if q["key"] == z["key"])
                slots = prepared["mounts"][z["key"]]
                if type(v["mount"]) is not int or not 0 <= v["mount"] < len(slots):
                    raise ValueError("Unknown mount " + z["key"])
                current.append(select(z, b, slots[v["mount"]], v, scene, windows))
            work = dict(supplied=True)
        outcomes[floor] = dict(**floor_result(current, b), **work)
        selected.extend(current)
    return (
        [s["choice"] for s in selected],
        [s["row"] for s in selected],
        {s["row"]["key"]: s["route"] for s in selected},
        outcomes,
    )


def plan(m, b, hashes):
    choices, rows, _, outcomes = resolve(m, b)
    return dict(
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
