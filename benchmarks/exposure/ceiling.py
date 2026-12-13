"""Optional post-reveal upper bound for the fixed utility. No BSA imports.

The platform geometry relaxation omits some service and access constraints.
Relax integer placements and outdoor overlaps as well. On each energy
interval the log chord underestimates the sound penalty. Price each window
with a nonnegative multiplier. Any prices give a valid upper bound after
recomputing every room maximum and both endpoints. The LP proposes prices
only. A loose bound does not imply a better design exists.
"""

import argparse
import heapq
import json
from pathlib import Path
from math import log10
import runpy
import numpy as np
import shapely as sh
from scipy import sparse
from scipy.optimize import linprog


def relaxed(groups, limit, attained, accuracy=1e-4, iterations=36):
    n = len(groups)
    gain = np.concatenate([v[0] for v in groups]) / n
    power = np.vstack([v[1] for v in groups]) / 10 ** ((limit - 20) / 10)
    first = np.cumsum([0] + [len(v[0]) for v in groups[:-1]])
    minima = np.minimum.reduceat(power, first, axis=0)
    start = max(1.0, float(np.max(minima.sum(axis=0))) - 1e-8)
    if not (start <= 100 and np.isfinite(power).all() and np.isfinite(gain).all()):
        raise ValueError("Feasibility of relaxed bound")
    ids = np.repeat(np.arange(n), [len(q[0]) for q in groups])
    rooms = sparse.coo_matrix(
        (-np.ones(len(ids)), (np.arange(len(ids)), ids)), shape=(len(ids), n + 1)
    )
    base = sparse.hstack([-power, rooms], format="csr")
    m = power.shape[1]

    def interval(lo, hi):
        slope = 10 * log10(hi / lo) / (hi - lo) if hi > lo else 0
        c = 10 * log10(lo) - slope * lo
        tail = np.array([[v] * m + [0.0] * n + [-1.0] for v in (lo, hi)])
        result = linprog(
            np.r_[np.zeros(m), np.ones(n + 1)],
            A_ub=sparse.vstack([base, sparse.csr_matrix(tail)]),
            b_ub=np.r_[-gain, lo * slope, hi * slope],
            bounds=[(0, None)] * m + [(None, None)] * (n + 1),
            method="highs",
        )
        u = np.maximum(0.0, result.x[:m]) if result.success else np.zeros(m)
        # Slacks from the LP never contribute to this certificate.
        difference = u.sum() - slope
        maxima = np.maximum.reduceat(gain - power @ u, first)
        value = (
            20 - c + max(lo * difference, hi * difference) + float(maxima.sum()) + 1e-6
        )
        return -value, lo, hi

    queue = [interval(start, 100.0)]
    for _ in range(iterations):
        neg, lo, hi = queue[0]
        if -neg - attained <= accuracy or hi - lo < 1e-7:
            break
        heapq.heappop(queue)
        middle = (lo * hi) ** 0.5
        for a, b in ((lo, middle), (middle, hi)):
            heapq.heappush(queue, interval(a, b))
    top = -queue[0][0]
    if top < attained:
        raise ValueError("An accepted design exceeds the relaxation")
    return dict(
        upper=top,
        width=top - attained,
        intervals=len(queue),
        relaxed_racks=list(map(lambda g: len(g[0]), groups)),
        indoor_trials=[int(g[2]) for g in groups],
    )


def discrete(groups, limit, target, max_nodes=40):
    """Test whether any relaxed combination can reach 'target'.

    S is the mean indoor utility. Necessary window energy is at most
    10^((S + 20 - target)/10) on a normalized scale. Replace this convex
    function by its chord on a closed interval of S. Minimize the largest
    violation across all windows with exactly one discrete choice per room.
    """
    from scipy.optimize import Bounds, LinearConstraint, milp

    n = len(groups)
    power = np.vstack([g[1] for g in groups]) / 10 ** ((limit - 20) / 10)
    gain = np.concatenate([g[0] for g in groups]) / n
    ids = np.repeat(np.arange(n), [len(g[0]) for g in groups])
    M = len(ids)
    binary = np.r_[np.ones(M), 0]
    A = sparse.csr_matrix((np.ones(M), (ids, np.arange(M))), shape=(n, M + 1))
    base = LinearConstraint(A, 1, 1)
    bounds = Bounds(np.r_[np.zeros(M), -np.inf], np.r_[np.ones(M), np.inf])
    queue = [
        (
            max(target - 20, sum(g[0].min() for g in groups) / n) - 1e-8,
            sum(g[0].max() for g in groups) / n + 1e-8,
        )
    ]
    leaves = []
    calls = 0
    while queue:
        lo, hi = queue.pop()
        if hi < lo:
            continue
        if calls >= max_nodes or hi - lo < 1e-9:
            return dict(closed=False, calls=calls, target=target)
        calls += 1
        e0 = 10 ** ((lo + 20 - target) / 10)
        slope = (10 ** ((hi + 20 - target) / 10) - e0) / (hi - lo)
        # The auxiliary variable is peak energy minus the chord.
        c = LinearConstraint(
            np.column_stack([power.T - slope * gain, -np.ones(power.shape[1])]),
            -np.inf,
            e0 - slope * lo,
        )
        band = LinearConstraint(np.r_[gain, 0], lo, hi)
        res = milp(
            np.r_[np.zeros(M), 1],
            integrality=binary,
            bounds=bounds,
            constraints=[base, band, c],
            options={"mip_rel_gap": 0.0, "time_limit": 30.0},
        )
        if res.status == 2:
            leaves.append([lo, hi, None])
            continue
        if res.status != 0:
            return dict(closed=False, calls=calls, target=target)
        if res.mip_dual_bound > 1e-6:
            leaves.append([lo, hi, float(res.mip_dual_bound)])
            continue
        pick = np.flatnonzero(res.x[:-1] > 0.5)
        score = gain[pick].sum()
        value = score + 20 - 10 * log10(max(1.0, power[pick].sum(axis=0).max()))
        if value >= target - 1e-7:
            return dict(
                closed=False, calls=calls, target=target, relaxed_value=float(value)
            )
        mid = score if lo + 1e-6 < score < hi - 1e-6 else (lo + hi) / 2
        queue.extend([(lo, mid), (mid, hi)])
    return dict(closed=True, calls=calls, target=target, intervals=sorted(leaves))


def prism_ranges(elements):
    """Use the surveyed solids directly, independently of proposed receivers."""
    windows = [e for e in elements if e["kind"] == "WINDOW"]
    polygons = sh.from_wkt([e["wkt"] for e in windows])
    low = np.array([e["z"] for e in windows])
    high = low + np.array([e["h"] for e in windows])

    def distances(xyz):
        x, y, z = xyz
        planar = sh.distance(polygons, sh.Point(x, y))
        vertical = np.maximum(0, np.maximum(low - z, z - high))
        return np.hypot(planar, vertical)

    return distances


def competitive(groups, limit, attained):
    """Remove only options whose optimistic score is below an attained value.

    For the other rooms, allow the highest utility and the quietest
    contribution to every window to come from different racks.
    """
    top = np.array([g.max() for g, _, _ in groups])
    quiet = np.stack([p.min(axis=0) for _, p, _ in groups])
    kept = []
    for i, (gain, power, tested) in enumerate(groups):
        other = np.arange(len(groups)) != i
        least_peak = (power + quiet[other].sum(axis=0)).max(axis=1)
        # Do not clip the lower end. A peak above the project limit
        # would be infeasible even with those favourable other choices.
        upper = (gain + top[other].sum()) / len(groups) + np.minimum(
            20.0, limit - 10 * np.log10(least_peak)
        )
        keep = upper >= attained - 1e-6
        if not keep.any():
            raise ValueError("No option reaches the submitted score")
        kept.append((gain[keep], power[keep], tested))
    return kept


def certify(trial, benchmarks):
    # Open only after the blinded inspection and identities have been locked.
    paired = trial / "paired"
    prior = runpy.run_path(str(benchmarks / "platform/ceiling.py"))
    read, sha = prior["read"], prior["sha"]
    file = read(trial / "results.json")
    frozen = file["frozen"]
    if (
        frozen["study"] not in ("exposure", "operating", "low-speed")
        or frozen != read(paired / "frozen.json")
        or read(paired / "visual.json") != file["visual"]
    ):
        raise ValueError("Revealed evidence required")
    judge = runpy.run_path(str(benchmarks / frozen["study"] / "judge.py"))["review"]
    out = []
    for c in frozen["cases"]:
        eligible = [
            r for r in file["results"] if r["case"] == c["case"] and r["passed"]
        ]
        if not eligible:
            continue
        d = paired / c["case"]
        paths = [d / "inputs" / name for name in ("building.json", "brief.json")]
        hashes = list(map(sha, paths))
        if hashes != [c["input"], frozen["brief"]]:
            raise ValueError("Input identity")
        m, b = map(read, paths)
        scores = {}
        for r in eligible:
            p = d / (r["slot"] + "-plan.json")
            if sha(p) != r["plan_sha256"]:
                raise ValueError("Submission identity")
            v = judge(m, b, read(p), hashes)
            if not v["passed"] or abs(v["quality"] - r["quality"]) > 1e-8:
                raise ValueError("Technical agreement")
            scores[r["arm"]] = v["quality"]
        (windows,) = m["receivers"].values()
        points = np.array([w["xyz"] for w in windows])
        ranges = (
            prism_ranges(m["elements"])
            if frozen["study"] in ("operating", "low-speed")
            else None
        )
        groups = [
            prior["ceiling_rows"](m, b, z, points, True, prism_distances=ranges)
            for z in m["zones"]
        ]
        before = [len(g[0]) for g in groups]
        if frozen["study"] == "low-speed":
            groups = competitive(groups, b["split"]["window_dba"], max(scores.values()))
        bound = relaxed(groups, b["split"]["window_dba"], max(scores.values()))
        if frozen["study"] == "low-speed":
            bound["before_screen"] = before
        bound["discrete"] = discrete(
            groups, b["split"]["window_dba"], max(scores.values()) + 1e-4
        )
        print(c["case"], scores, bound["upper"], bound["width"], flush=True)
        out.append(dict(building=c["building"], scores=scores, **bound))
    return dict(revision=frozen["revision"], technical_bounds=out, release_credit=False)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("trial", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    results = certify(a.trial, Path(__file__).resolve().parents[1])
    with a.output.open("x", encoding="utf8", newline="\n") as f:
        json.dump(results, f, indent=2, allow_nan=False)
        f.write("\n")
