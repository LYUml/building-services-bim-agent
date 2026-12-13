"""After unmasking, bound the fixed platform design utility without calling the BSA solver.

Relax columns, minimum receiver distance and outdoor separation. Keep the
full circular set-out envelope against the convex hull. A feasible solution has
to survive these tests. Round coverage outwards and include numerical slack.
"""

import argparse
from functools import cache
import hashlib
import json
import math
from pathlib import Path
import runpy

import numpy as np
import shapely as sh

here = Path(__file__).resolve().parent
independent = runpy.run_path(str(here / "judge.py"))
judge = independent["base"]


def read(f):
    return json.loads(f.read_bytes().decode("utf-8-sig"))


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


@cache
def low_intersection():
    return runpy.run_path(str(here.parent / "low-speed/judge.py"))["operating"]


def operating_reaches(d, b, span):
    """Optimistically combine the longest throws of all offered terminals."""
    curves = {"TMRA": b["products"]["tmra"][str(d[8])]}
    if d[8] == 254:
        curves["TMS20"] = b["tms20"]["rows"]
    q = min(b["cooling_speeds_lps"][d[0]]) / 0.4719474432
    radii = []
    for name in b["split"]["terminal_models"]:
        if name == "TMS20" and d[8] != 254:
            continue
        rows = curves[name]
        _, trim, clean, dirty = judge["fan"](
            d, span, b, lambda *_: None, alternative=rows
        )
        low = 0.3048 * judge["line"](rows, q, 3)
        if b["split"].get("low_fan_network"):
            # Take the shortest throw for each terminal before relaxing the
            # terminal choice. The H balance fixes its resistance at L.
            item = dict(indoor=d[0], mm=d[8], terminal=name, lps=d[5], trim_pa=trim)
            checks = low_intersection()(item, dict(span_m=span), b)
            low = min(low, *(v["t50_m"] for v in checks.values()))
        radii.append([clean, dirty, low])
    return np.max(radii, axis=0)


def ceiling_rows(m, b, z, points, circular, *, prism_distances=None):
    d, _ = judge["unit"](z, b)
    cfg = b["split"]
    prod = b["products"]["devices"][d[0]]
    poly = sh.from_wkt(z["wkt"])
    enlarged = poly.buffer(1e-7)
    sh.prepare(enlarged)
    corridor = poly.buffer(0.005 + 1e-7)
    sh.prepare(corridor)
    sight = poly.buffer(0.00001 + 1e-7)
    sh.prepare(sight)
    use_rays = not poly.equals(poly.convex_hull)
    vertices = sh.get_coordinates(poly)
    # Necessary half-planes. Project the same finite buffer as the judge on every hull normal.
    hull = sh.orient_polygons(poly.convex_hull)
    edges = np.asarray(hull.exterior.coords)
    normals = np.diff(edges, axis=0)[:, [1, 0]] * [1.0, -1.0]
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    limits = np.sum(edges[:-1] * normals, axis=1)
    x, y, r, t = poly.bounds
    grid = np.array(
        [
            [i, j]
            for i in np.arange(x + 0.06, r, 0.12)
            for j in np.arange(y + 0.06, t, 0.12)
        ]
    )
    grid = grid[sh.within(sh.points(grid), poly)]
    side = max(0.45, d[7] / 2000 + 0.075)
    tol = cfg["setout_tolerance_m"]
    rows = []
    relaxed = 0
    operating = prism_distances is not None
    fans = {}
    for span in cfg["spans_m"]:
        if operating:
            fans[span] = operating_reaches(d, b, span)
        else:
            clean, dirty = judge["fan"](d, span, b, lambda *_: None)[2:]
            fans[span] = clean, dirty, dirty
    low_weight = 15 if operating else 0
    for bay in m["mounts"][z["key"]]:
        a = np.asarray(bay["anchor"])
        axis = np.asarray(bay["along"])
        inside = np.array([-axis[1], axis[0]])
        assert abs(np.linalg.norm(axis) - 1) < 1e-9
        slope = normals @ inside
        radius = prod["size_mm"][1] / 2000
        upper = -np.inf
        for span, low, high in bay["depths"]:
            ends = axis * span * 0.5
            # A few nanometres of numerical slack on envelope and depth bounds.
            outline = sh.LineString([a + ends, a - ends]).buffer(max(0.51, side))
            rhs = (
                limits
                - (normals @ sh.get_coordinates(outline).T).max(axis=1)
                - tol * abs(slope)
                + 1e-8
            )
            left = slope < -1e-10
            right = slope > 1e-10
            if np.any((~left) & (~right) & (rhs < -1e-7)):
                continue
            bottom = max(low + tol, (rhs[left] / slope[left]).max())
            top = min(high - tol, (rhs[right] / slope[right]).min())
            depths = (
                np.arange(
                    math.ceil((bottom - 1e-7) * 200), math.floor((top + 1e-7) * 200) + 1
                )
                / 200
            )
            if not len(depths):
                continue
            relaxed += len(depths) * 2
            clean, dirty, low_throw = fans[span]
            for start in [a + ends, a - ends]:
                diffs = grid - start
                station = diffs @ inside
                transverse = diffs @ axis
                steps = np.array([-tol, 0.0, tol])[:, None] + depths

                def count(reach):
                    dist = (round(reach * 1e6) + 0.501) / 1e6 + 1e-8
                    delta = dist**2 - transverse**2
                    possible = delta >= 0
                    root = np.sqrt(delta[possible])
                    # Count intervals by sorted endpoints. Occluded samples may count.
                    enter = np.sort(station[possible] - root)
                    leave = np.sort(station[possible] + root)
                    n = np.searchsorted(enter, steps, "right") - np.searchsorted(
                        leave, steps, "left"
                    )
                    return n.min(axis=0) / len(grid)

                far = np.maximum.reduce(
                    [
                        np.hypot(*(v - start - steps[:, :, None] * inside).T).max(
                            axis=1
                        )
                        for v in vertices
                    ]
                )
                # Every line here is shorter than 10 m even at the furthest approved rack.
                if top - side + max(bay["setbacks_m"]) >= 10:
                    raise ValueError("Outside the linear route term")
                reach = count(clean)
                restricted = count(dirty)
                reduced = count(low_throw) if operating else restricted
                score = (
                    15 * reach
                    + (35 - low_weight) * restricted
                    + low_weight * reduced
                    + 15 * np.minimum(1, dirty / far)
                    + 15
                    - 1.5 * (depths - side)
                )
                # Hull screening can retain an impossible aisle across a recess.
                # Check only entries which could raise this bay's upper bound.
                for ix in np.argsort(-score):
                    if score[ix] <= upper:
                        break
                    centres = a + steps[:, ix, None] * inside
                    paths = sh.linestrings(
                        np.stack([centres + ends, centres - ends], axis=1)
                    )
                    if not np.all(
                        sh.covers(
                            enlarged, sh.buffer(paths, max(0.51, side), quad_segs=16)
                        )
                    ):
                        continue
                    routes = sh.linestrings(
                        np.stack(
                            [
                                centres,
                                np.broadcast_to(a + 0.15 * inside, centres.shape),
                            ],
                            axis=1,
                        )
                    )
                    strips = sh.buffer(routes, 0.22, cap_style="flat")
                    if not np.all(sh.covers(corridor, strips)):
                        continue
                    if (
                        circular
                        and np.min(sh.distance(paths, poly.boundary))
                        < max(0.51, side) - 1e-7
                    ):
                        continue
                    if not use_rays:
                        upper = float(score[ix])
                        break
                    # Rays in a slightly enlarged room can only overestimate visibility.
                    origins = start + steps[:, ix, None] * inside
                    p0, p1 = np.broadcast_arrays(origins[:, None, :], grid[None, :, :])
                    rays = sh.linestrings(np.stack([p0, p1], axis=2))
                    visible = sh.covers(sight, rays)
                    distances = np.linalg.norm(p0 - p1, axis=2)

                    def cap_reach(rad):
                        inside_throw = (
                            distances <= (round(rad * 1e6) + 0.501) / 1e6 + 1e-8
                        )
                        return np.mean(visible & inside_throw, axis=1).min()

                    upper = max(
                        upper,
                        float(
                            score[ix]
                            + 15 * (cap_reach(clean) - reach[ix])
                            + (35 - low_weight) * (cap_reach(dirty) - restricted[ix])
                            + low_weight * (cap_reach(low_throw) - reduced[ix])
                        ),
                    )
        if not np.isfinite(upper):
            continue
        for back in bay["setbacks_m"]:
            xyz = [
                *(a - (back + radius) * inside),
                z["z"] + z["h"] - cfg["condenser_drop_m"],
            ]
            distance = (
                prism_distances(xyz)
                if operating
                else np.linalg.norm(points - xyz, axis=1)
            )
            energy = (
                10 ** ((prod["cooling_lwa"] - 11) / 10)
                * cfg["directivity"]
                / distance**2
            )
            rows.append((upper - 1.5 * back, energy))
    return np.array([v[0] for v in rows]), np.stack([v[1] for v in rows]), relaxed


def cap(m, b, circular=False):
    cfg = b["split"]
    points = np.asarray([w["xyz"] for w in m["receivers"][m["zones"][0]["floor"]]])
    groups = [ceiling_rows(m, b, z, points, circular) for z in m["zones"]]
    n = len(groups)
    # Every future source adds at least its minimum acoustic energy at each
    # window. It cannot earn more than its own best indoor utility.
    upper = [0.0] * (n + 1)
    lower = [0.0] * (n + 1)
    for j in reversed(range(n)):
        scores, power, _ = groups[j]
        upper[j] = upper[j + 1] + scores.max() / n
        lower[j] = lower[j + 1] + power.min(axis=0)
    count = 0
    winner = -math.inf

    def branch(index, score, sound):
        nonlocal winner, count
        scores, power, _ = groups[index]
        total = sound + power
        allowance = (total + lower[index + 1]).max(axis=1)
        bound = (
            score
            + scores / n
            + upper[index + 1]
            + np.clip(cfg["window_dba"] - 10 * np.log10(allowance), 0, 20)
        )
        count += len(bound)
        if index + 1 == n:
            winner = max(winner, float(bound.max()))
        else:
            for k in np.argsort(-bound):
                if bound[k] <= winner:
                    break
                branch(index + 1, score + scores[k] / n, total[k])

    branch(0, 0.0, 0.0)
    return dict(
        relaxed_indoor_positions=[g[2] for g in groups],
        rack_counts=[len(g[0]) for g in groups],
        evaluations=count,
        ceiling=winner + 1e-6,
    )


def clearances(m, b, p):
    by_key = {z["key"]: z for z in m["zones"]}
    offsets = [-b["split"]["setout_tolerance_m"], 0.0, b["split"]["setout_tolerance_m"]]
    result = {}
    for choice in p["choices"]:
        key = choice["key"]
        room = by_key[key]
        bay = m["mounts"][key][choice["mount"]]
        t = np.asarray(bay["along"])
        delta = t * 0.5 * choice["span_m"]
        boundary = sh.from_wkt(room["wkt"]).boundary
        distances = []
        for offset in offsets:
            centre = np.asarray(bay["anchor"]) + (
                choice["depth_m"] + offset
            ) * np.array([-t[1], t[0]])
            distances.append(
                round(
                    1000
                    * sh.LineString([centre - delta, centre + delta]).distance(
                        boundary
                    ),
                    6,
                )
            )
        result[key] = distances
    return result


def certify(paired):
    frozen = read(paired / "frozen.json")
    if frozen["study"] != "platform" or not (paired / "visual.json").exists():
        raise ValueError("Use sealed platform records")
    data = []
    for row in frozen["cases"]:
        case = paired / row["case"]
        f = case / "inputs/building.json"
        g = case / "inputs/brief.json"
        hashes = [sha(f), sha(g)]
        if hashes != [row["input"], frozen["brief"]]:
            raise ValueError("Changed inputs")
        m, b = read(f), read(g)
        high = cap(m, b)
        achieved = []
        for arm in ("A", "B"):
            submission = case / (arm + "-plan.json")
            if (
                sha(submission)
                != read(case / (arm + "-submission.json"))["plan_sha256"]
            ):
                raise ValueError("Changed submission")
            grade = independent["review"](m, b, read(submission), hashes)
            if not grade["passed"] or grade["quality"] > high["ceiling"]:
                raise ValueError("Invalid lower or upper bound")
            achieved.append(grade["quality"])
        exact = cap(m, b, circular=True)
        a, bplan = [read(case / (arm + "-plan.json")) for arm in ("A", "B")]
        if a["choices"] != bplan["choices"]:
            raise ValueError("Expected the recorded tied choices")
        distances = clearances(m, b, a)
        if min(map(min, distances.values())) < 510 or max(achieved) > exact["ceiling"]:
            raise ValueError("Check the circular allowance")
        # Report any single-step shortening admitted by the faceted geometry but
        # below the continuous 510 mm project clearance. No change to either file.
        examples = []
        for choice in a["choices"]:
            key = choice["key"]
            shifted = dict(
                a,
                choices=[
                    dict(v, depth_m=round(v["depth_m"] - 0.005, 6))
                    if v["key"] == key
                    else v
                    for v in a["choices"]
                ],
            )
            value = min(clearances(m, b, shifted)[key])
            if value >= 510:
                continue
            review = independent["review"](m, b, shifted, hashes)
            if review["passed"] and review["quality"] > max(achieved):
                examples.append(
                    dict(
                        key=key,
                        depth_m=round(choice["depth_m"] - 0.005, 6),
                        mm=value,
                        faceted_score=review["quality"],
                    )
                )
        result = dict(
            building=m["building"],
            achieved=achieved,
            circular_ceiling=exact["ceiling"],
            min_wall_clearances_mm=distances,
            rejected_shortcuts=examples,
            **high,
        )
        data.append(result)
        print(result, flush=True)
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("paired", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    result = certify(a.paired)
    with a.out.open("x", encoding="utf8") as stream:
        json.dump(result, stream, allow_nan=False, indent=2)
        stream.write("\n")
