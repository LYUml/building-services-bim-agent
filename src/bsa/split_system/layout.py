"""Combine room alternatives, resolve constraints and reconstruct a floor plan."""

import math

import numpy as np

from bsa.air_coverage import coverage as coverage, throw_grid as grid
from bsa.field import spaces

from . import terminal_catalogue as terminals
from . import facade, geometry, intake, joint, performance, reach, service_zones
from .siting import retain
from .siting import (
    select as select,
    floor_result as floor_result,
    noise_score as noise_score,
    row_score as row_score,
    reduced_radius as reduced_radius,
)
from .siting_search import (
    bounds as bounds,
    options as options,
)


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
        regions = [part["zone"] for part in service_zones.mapping(m["zones"], b, choices)]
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
