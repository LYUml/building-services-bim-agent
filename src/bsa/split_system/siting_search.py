"""Generate physical station alternatives and bound their reachable coverage."""

import math

import numpy as np
import shapely as sh

from bsa.air_coverage import SightGrid
from bsa.field import spaces
from bsa.roomair import air_path, thermal_loads
from bsa.unit_selection.capacity import choose

from . import terminal_catalogue as terminals
from . import geometry, performance, reach, service_zones, shadows, sound
from .siting import _receiver_energy, reduced_radius, row_score, select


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
        service_zones.bind(scene, zone, circuit, b)
    load = scene["circuit_duty"] if "circuit_duty" in scene else thermal_loads.duty(zone, b)
    device = choose(load, b, zone)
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
    sight = SightGrid(p)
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
                    checks.append(air_path.hydraulic(alt, s, b, terminal=model)["t50_m"])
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
