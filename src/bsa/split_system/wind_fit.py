"""Resolve conflicts between candidate condenser positions and other services."""

from collections import Counter
import math

import numpy as np
import shapely as sh
from shapely.affinity import affine_transform

from . import joint, performance

GRID = 200  # installation depths use 5 mm increments
MAX_DEPTHS = 24
MAX_TRIES = 8


def local_bounds(slot):
    """Axes along the service run into the room and parallel to the indoor unit."""
    u, v = slot["along"]
    x, y = slot["anchor"]
    if not math.isclose(math.hypot(u, v), 1, rel_tol=1e-8):
        raise ValueError("Invalid service bearing")
    return [-v, u, u, v, v * x - u * y, -u * x - v * y]


def positions(candidate, blockers, tolerance):
    """Find clear depths on this axis only. Never extend the three services."""
    slot = candidate["route"]["slot"]
    choice = candidate["choice"]
    old = choice["depth_m"]
    regions = candidate["reservations"]
    if any(
        sh.dwithin(regions["outdoor"], other["footprint"], joint.TOUCH_M)
        for other in blockers
    ):
        return [], "Outdoor reservation"
    if not {"services", "indoor"} <= regions.keys():
        return [], "No movable corridor"
    # At each authorized interval intersect the minimum line length at the
    # less favourable set-out. Layout.select checks both tolerance extremes.
    ref = candidate["row"]["services"]["refrigerant"]
    shortest = min(ref["liquid_m"], ref["gas_m"])
    limit = performance.DATA["devices"][choice["indoor"]]["min_m"]
    minimum = old - shortest + limit + tolerance
    spans = []
    for span, lo, hi in slot["depths"]:
        if span != choice["span_m"]:
            continue
        lower = math.ceil(max(minimum, lo + tolerance) * GRID - 1e-7)
        upper = min(
            math.ceil(old * GRID - 1e-7) - 1, math.floor((hi - tolerance) * GRID + 1e-7)
        )
        if upper >= lower:
            spans.append(np.arange(lower, upper + 1))
    if not spans:
        return [], "Line or bay limit"
    depths = np.unique(np.concatenate(spans))[::-1] / GRID
    transform = local_bounds(slot)
    # Rotate the exact existing reserved rectangles into local coordinates.
    # Only the indoor rectangle translates. The outer end of the run stays put.
    clipped = sh.union_all(
        [affine_transform(other["footprint"], transform) for other in blockers]
    )
    sh.prepare(clipped)
    low, y0, high, y1 = affine_transform(regions["services"], transform).bounds
    far = high + depths - old
    keep = (far > low) & ~sh.dwithin(clipped, sh.box(low, y0, far, y1), joint.TOUCH_M)
    if not np.any(keep):
        return [], "Service corridor"
    depths = depths[keep]
    low, y0, high, y1 = affine_transform(regions["indoor"], transform).bounds
    depths = depths[
        ~sh.dwithin(
            clipped,
            sh.box(low + depths - old, y0, high + depths - old, y1),
            joint.TOUCH_M,
        )
    ]
    if not depths.size:
        return [], "Indoor access"
    if depths.size > MAX_DEPTHS:
        depths = depths[np.linspace(0, depths.size - 1, MAX_DEPTHS, dtype=int)]
    return depths.tolist(), None


def conflict(candidate, other):
    a, b = candidate["z_band"]
    c, d = other["z_band"]
    contacts = []
    for part, p in candidate["reservations"].items():
        for reserved, q in other["reservations"].items():
            if not sh.dwithin(p, q, joint.TOUCH_M):
                continue
            cut = p.intersection(q)
            if cut.is_empty:
                cut = sh.shortest_line(p, q)
            contacts.append(
                dict(
                    part=part,
                    against=reserved,
                    area_m2=round(cut.area, 8),
                    bounds_m=[round(x, 6) for x in cut.bounds],
                )
            )
    if not contacts or min(b, d) < max(a, c):
        raise ValueError("Cannot reproduce the proposed installation conflict")
    return dict(
        key=other["row"]["key"], height_m=[max(a, c), min(b, d)], contacts=contacts
    )


def clear(groups, builders, b, reject):
    """Test a shorter installation where a one-choice circuit blocks an improvement."""
    fixed = [g[0] for g in groups if len(g) == 1]
    moves = []
    for group in groups:
        base = group[0]
        for trial in group[1:]:
            blockers = [r for r in fixed if joint.overlap(r, trial)]
            if not blockers:
                continue
            key = trial["row"]["key"]
            story = dict(
                key=key,
                proposal=trial["choice"],
                component_hours=trial["component_hours"],
                blocked_by=[conflict(trial, r) for r in blockers],
                tests=0,
                accepted=None,
                rejected={},
            )
            moves.append(story)
            depths, limit = positions(trial, blockers, b["split"]["setout_tolerance_m"])
            if limit:
                story["stop"] = limit
                continue
            reasons = Counter()
            for depth in depths:
                story["tests"] += 1
                try:
                    item = builders[key](dict(trial["choice"], depth_m=depth))
                except ValueError as exc:
                    reasons[str(exc)] += 1
                    continue
                reason = reject(base, item)
                if reason is None and any(joint.overlap(item, r) for r in fixed):
                    reason = "Clearance"
                if reason:
                    reasons[reason] += 1
                    continue
                # Preserve the bearing, terminal, operating point and platform.
                if item["wind"] != trial["wind"]:
                    raise ValueError("Changing indoor depth changed the wind exposure")
                group.append(item)
                story["accepted"] = item["choice"]
                break
            story["rejected"] = dict(reasons)
            story["stop"] = "Recovered" if story["accepted"] else "Service checks"
    return moves


def ventilation(m, b, plan, chosen):
    from . import hood_allowance, outdoor_fit, outdoor_retention

    ref = plan["balanced_ventilation"]
    revised = outdoor_fit.check(m, b, chosen, prior=outdoor_retention.history(plan))
    for scenario in (lambda n: n, hood_allowance.governing):
        if (
            scenario(revised["noise"])["worst_dba"]
            > scenario(ref["noise"])["worst_dba"] + 1e-6
        ):
            raise ValueError("Higher combined ventilation and condenser noise")


def coordinate(m, b, plan, groups, builders, select, reject):
    chosen, summary = select(groups, b)
    blocked = []
    failed = []
    skipped = []
    if summary["status"] in ("receiver_or_clearance", "moved"):
        blocked = clear(groups, builders, b, reject)
        if any(r["accepted"] for r in blocked):
            chosen, summary = select(groups, b)
    if "balanced_ventilation" in plan:
        while summary["status"] == "moved":
            try:
                ventilation(m, b, plan, chosen)
                break
            except ValueError as exc:
                # Never cut a single room on evidence about the complete design.
                failure = str(exc)
            indices = tuple(
                next(i for i, t in enumerate(g) if t is pick)
                for g, pick in zip(groups, chosen, strict=True)
            )
            if not any(indices) or indices in skipped:
                raise ValueError("Invalid outdoor air retry")
            skipped.append(indices)
            failed.append(
                dict(
                    choices=[t["choice"] for t in chosen],
                    reason=failure,
                    moves=[
                        t["choice"]["key"]
                        for t, i in zip(chosen, indices, strict=True)
                        if i
                    ],
                )
            )
            if len(failed) == MAX_TRIES:
                chosen = [g[0] for g in groups]
                summary.update(status="ventilation", selected_dba=summary["worst_dba"])
                break
            chosen, summary = select(groups, b, excluded=skipped)
        if failed and summary["status"] != "moved":
            summary.update(status="ventilation", rejected_layout=failed[-1]["reason"])
    summary["coordination"] = dict(
        blocked=blocked, failed=failed, retry_limit=len(failed) == MAX_TRIES
    )
    return chosen, summary
