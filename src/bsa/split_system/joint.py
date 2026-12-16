"""Select one real service bay per room against simultaneous window sound.

After normalization, peak energy e is in [1,100]. Maximize mean room
utility + 20 - 10 log10(e). Minimize the equivalent loss. A chord of
log10 is a lower bound, tight at both ends. Re-solve at interior optima.
Only the retained feasible engineering options enter this discrete search.
"""

import math
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix
import shapely as sh
from .reach import misses, network_miss

# Absorb projection roundoff at contact. This is no installation allowance.
TOUCH_M = 1e-8


def overlap(a, b):
    a0, a1 = a.get("z_band", (-math.inf, math.inf))
    b0, b1 = b.get("z_band", (-math.inf, math.inf))
    return a0 <= b1 and b0 <= a1 and sh.dwithin(a["footprint"], b["footprint"], TOUCH_M)


def conflicts(groups):
    """Find pairs from distinct rooms without materializing the within-room Cartesian product."""
    start = 0
    previous = []
    for group in groups:
        bands = [q.get("z_band", (-math.inf, math.inf)) for q in group]
        low, high = min(lo for lo, hi in bands), max(hi for lo, hi in bands)
        shapes = np.array([q["footprint"] for q in group], dtype=object)
        bounds = sh.total_bounds(shapes)
        for base, z0, z1, box, tree, other in previous:
            if (
                z0 > high
                or low > z1
                or any(
                    bounds[k] > box[k + 2] + TOUCH_M or box[k] > bounds[k + 2] + TOUCH_M
                    for k in (0, 1)
                )
            ):
                continue
            for offset in range(0, len(group), 64):
                new, old = tree.query(
                    shapes[offset : offset + 64], predicate="dwithin", distance=TOUCH_M
                )
                for i, j in zip(new, old, strict=True):
                    a, b = bands[offset + i]
                    c, d = other[j]
                    if a <= d and c <= b:
                        yield base + int(j), start + offset + int(i)
        previous.append((start, low, high, bounds, sh.STRtree(shapes), bands))
        start += len(group)


def choose(
    groups,
    limit,
    *,
    tolerance=1e-5,
    max_calls=100,
    minimize_wind=False,
    preserve=False,
    protect_flow=False,
    excluded=(),
):
    if not groups or not math.isfinite(limit) or tolerance <= 0 or max_calls < 1:
        raise ValueError("Check simultaneous source options and project limit")
    feasible = [[c for c in group if c["ok"]] for group in groups]
    if not all(feasible):
        raise ValueError("No compliant indoor alternative for one or more rooms")
    n = len(feasible)
    options = [c for group in feasible for c in group]
    ids = np.repeat(np.arange(n), list(map(len, feasible)))
    counts = len(ids)
    # Any energy below the 20 dB credit cap has equal value.
    power = np.stack([c["energy"] for c in options]) / 10 ** ((limit - 20) / 10)
    if (
        power.ndim != 2
        or not power.shape[1]
        or not np.isfinite(power).all()
        or (power <= 0).any()
    ):
        raise ValueError("Invalid common acoustic energy table")
    score = np.asarray([c["score"] for c in options])
    high = np.array([score[ids == i].max() for i in range(n)])
    penalty = (high[ids] - score) / n
    model_rows = ids.tolist()
    model_cols = list(range(counts))
    model_vals = [1.0] * counts
    lhs = [1.0] * n
    rhs = [1.0] * n
    # Intersect real plan footprints only when the elevation bands overlap.
    for a, b in conflicts(feasible):
        model_rows.extend([len(rhs)] * 2)
        model_cols.extend([a, b])
        model_vals.extend([1.0, 1.0])
        lhs.append(-np.inf)
        rhs.append(1.0)
    conflict_count = len(rhs) - n
    # An outdoor-air conflict is evidence about one complete assignment.
    # The same room option may work with another choice next door.
    for combination in excluded:
        if len(combination) != n:
            raise ValueError("Incomplete rejected installation")
        for group, start, index in zip(
            feasible,
            np.cumsum([0] + list(map(len, feasible[:-1]))),
            combination,
            strict=True,
        ):
            if type(index) is not int or not 0 <= index < len(group):
                raise ValueError("Invalid rejected station")
            model_rows.append(len(rhs))
            model_cols.append(int(start) + index)
            model_vals.append(1.0)
        lhs.append(-np.inf)
        rhs.append(n - 1)
    if minimize_wind and (preserve or protect_flow):
        raise ValueError("Select one primary optimisation objective")
    if minimize_wind or preserve or protect_flow:
        # First optimize the integer count, with all windows and conflicts.
        # Only the tied minimum enters the usual quality comparison.
        if minimize_wind:
            cost = np.array([c["component_hours"] for c in options])
            if cost.dtype.kind not in "iu" or cost.min() < 0 or cost.max() > 8760:
                raise ValueError("Invalid opposing wind hours")
        else:
            # Integer priorities among retained alternatives. One fewer failed
            # flow outranks n changes, then prefer a panel-only replacement.
            cost = np.array([misses(c) * (n + 1) + network_miss(c) for c in options])
            if preserve:
                edits = np.array([int(not c.get("retained", False)) for c in options])
                moves = np.array(
                    [
                        int(
                            not c.get("retained", False)
                            and not c.get("terminal_only", False)
                        )
                        for c in options
                    ]
                )
                cost = cost * (n + 1) ** 2 + edits * (n + 1) + moves
        assignment = coo_matrix(
            (model_vals, (model_rows, model_cols)), shape=(len(rhs), counts)
        ).tocsc()
        result = milp(
            cost,
            integrality=np.ones(counts),
            bounds=Bounds(0, 1),
            constraints=[
                LinearConstraint(assignment, lhs, rhs),
                LinearConstraint(power.T, -np.inf, 100),
            ],
            options={"mip_rel_gap": 0.0},
        )
        if (
            not result.success
            or not math.isfinite(result.fun)
            or abs(result.fun - round(result.fun)) > 1e-5
        ):
            raise ValueError(
                "No verified wind minimum" if minimize_wind else "No feasible revision"
            )
        minimum = round(result.fun)
        model_rows.extend([len(rhs)] * counts)
        model_cols.extend(range(counts))
        model_vals.extend(cost)
        lhs.append(minimum)
        rhs.append(minimum)
    # Add receiver constraints lazily. An omitted receiver can only lower
    # the optimum of this relaxation. Check ALL windows at each solution.
    included = set()

    def include(k):
        model_rows.extend([len(rhs)] * (counts + 1))
        model_cols.extend(range(counts + 1))
        model_vals.extend([*power[:, k], -1.0])
        lhs.append(-np.inf)
        rhs.append(0.0)
        included.add(k)

    floor = sum(power[ids == i].min(axis=0) for i in range(n))
    include(int(floor.argmax()))
    lower = max(1.0, float(floor.max()))
    if lower > 100:
        raise ValueError("No simultaneous placement below the window limit")
    todo = [(lower, 100.0, 0.0)]
    loss = math.inf
    selected = None
    calls = 0
    remaining = math.inf
    while todo:
        left, right, bound = todo.pop()
        if loss - bound <= tolerance:
            continue
        if calls >= max_calls:
            remaining = min(remaining, bound)
            continue
        slope = 10 * math.log10(right / left) / (right - left) if right > left else 0.0
        intercept = 10 * math.log10(left) - slope * left
        model = coo_matrix(
            (model_vals, (model_rows, model_cols)), shape=(len(rhs), counts + 1)
        ).tocsc()
        solution = milp(
            np.r_[penalty, slope],
            integrality=np.r_[np.ones(counts), 0],
            bounds=Bounds(np.r_[np.zeros(counts), left], np.r_[np.ones(counts), right]),
            constraints=LinearConstraint(model, lhs, rhs),
            options={"mip_rel_gap": 0.0},
        )
        calls += 1
        if solution.status == 2:
            continue
        if not solution.success or not np.isfinite(solution.mip_dual_bound):
            raise ValueError("No trustworthy simultaneous placement bound")
        idx = np.flatnonzero(solution.x[:-1] > 0.5)
        if len(idx) != n or list(ids[idx]) != list(range(n)):
            raise ValueError("Incomplete simultaneous solution")
        at = power[idx].sum(axis=0)
        peak = max(1.0, float(at.max()))
        y = float(np.clip(solution.x[-1], left, right))
        lb = max(bound, float(solution.mip_dual_bound) + intercept - 1e-7)
        if peak <= 100:
            exact = float(penalty[idx].sum()) + 10 * math.log10(peak)
            if exact < loss:
                selected = idx
                loss = exact
        if loss - lb <= tolerance:
            continue
        missed = [int(k) for k in np.flatnonzero(at > y + 1e-8) if k not in included]
        if missed:
            for k in missed:
                include(k)
            todo.append((left, right, lb))
        elif left + 1e-8 < y < right - 1e-8:
            todo.extend([(y, right, lb), (left, y, lb)])
        else:
            remaining = min(remaining, lb)
    if selected is None:
        raise ValueError(
            "No verified simultaneous placement under the current constraints"
        )
    gap = max(0.0, loss - remaining)
    chosen = [options[i] for i in selected]
    if minimize_wind and sum(c["component_hours"] for c in chosen) != minimum:
        raise ValueError("Wind objective changed")
    if (preserve or protect_flow) and int(cost[selected].sum()) != minimum:
        raise ValueError("Flow review or revision count changed")
    if any(overlap(v, u) for i, u in enumerate(chosen) for v in chosen[:i]):
        raise ValueError("Outdoor service reservations overlap")
    return chosen, dict(
        solver="scipy.optimize.milp",
        states=calls,
        stations=list(map(len, feasible)),
        receiver_count=power.shape[1],
        constrained_receivers=len(included),
        conflicts=conflict_count,
        **(dict(minimum_unit_hours=minimum) if minimize_wind else {}),
        **(
            dict(
                minimum_replacements=int(edits[selected].sum()),
                terminal_only=sum(bool(c.get("terminal_only")) for c in chosen),
            )
            if preserve
            else {}
        ),
        **(
            dict(
                remaining_speed_checks=sum(misses(c) for c in chosen),
                remaining_network_checks=sum(network_miss(c) for c in chosen),
            )
            if preserve or protect_flow
            else {}
        ),
        search_complete=gap <= tolerance,
        retained_score_gap_bound=max(gap, tolerance),
    )
