"""Anonymous single-floor scoring. Independent equations and bisection, no BSA imports."""

import math
import numpy as np
import shapely as sh


def unit(z, b):
    t = b["loads"]
    a, g, h = z["net_area_m2"], z["glass_m2"], z["h"]
    m = a * h * t["ach"] * t["rho"] / 3600
    htc = (
        m * t["cp"]
        + a * sum(t[i] * z[i] for i in ("roof", "base"))
        + g * t["glass"]
        + (h * z["facade_m"] - g) * t["wall"]
    )
    sens = (
        htc * (t["hot_c"] - t["cool_c"])
        + a * t["internal_w_m2"]
        + g * t["solar_glass_w_m2"]
    )
    wet = m * t["latent_heat"] * t["delta_w"] + a * t["latent_w_m2"]
    heat = htc * (t["heat_c"] - t["cold_c"])
    return min(
        (
            d
            for d in b["devices"]
            if min(d[2] / (sens + wet), d[3] / sens, (d[2] - d[3]) / wet, d[4] / heat)
            >= t["margin"]
        ),
        key=lambda d: d[2],
    ), wet


def line(table, q, idx):
    for a, c in zip(table, table[1:]):
        if a[0] <= q <= c[0]:
            return a[idx] + (c[idx] - a[idx]) * (q - a[0]) / (c[0] - a[0])
    raise ValueError("curve range")


def fan(d, span, b, test, *, alternative=None):
    p = b["products"]
    g = b["limits"]
    cfg = b["split"]
    u = p["devices"][d[0]]
    curve = p["fan_samples"][u["fan"]]
    q, diam = d[5], d[8] / 1000
    rows = p["tmra"][str(d[8])] if alternative is None else alternative
    term = [[t[0] * 0.4719474432, *t[1:]] for t in rows]
    vel = q * 0.004 / (math.pi * diam**2)
    duct = (g["k"] + (span - 1.42) * g["friction_factor"] / diam) * b["loads"][
        "rho"
    ] * vel**2 / 2 + g["return_pa"]

    def surplus(x):
        return line(curve, x, 1) - line(term, x, 4) * 249.08891 - duct * (x / q) ** 2

    trim = surplus(q)
    test(
        vel <= g["maximum_speed"]
        and line(curve, q, 1) - trim <= d[6]
        and 0 <= trim <= cfg["trim_limit_pa"],
        "static",
    )
    test(
        next(t[5] for t in term if t[0] >= q) <= cfg["nc_max"]
        and u["indoor_high_dba"] <= cfg["indoor_rating_limit"],
        "indoor noise",
    )
    lo = max(term[0][0], curve[0][0])
    hi = q
    for _ in range(52):
        mid = (lo + hi) * 0.5
        if surplus(mid) > (trim + cfg["filter_allowance_pa"]) * (mid / q) ** 2:
            lo = mid
        else:
            hi = mid
    test(
        lo / q >= cfg["min_delivery"]
        and abs(surplus(lo) - (trim + cfg["filter_allowance_pa"]) * (lo / q) ** 2)
        < 1e-6,
        "filter flow",
    )
    return lo, trim, line(term, q, 3) * 0.3048, line(term, lo, 3) * 0.3048


def review(m, b, p, hashes, *, installation=False):
    failures = []
    checks = 0
    key = "plan"

    def test(ok, name):
        nonlocal checks
        checks += 1
        if not ok:
            failures.append(key + " " + name)

    test(
        p.get("building") == m["building"]
        and p.get("input_sha256") == hashes
        and p.get("construction_approved") is False,
        "identity",
    )
    choices = {v["key"]: v for v in p.get("choices", [])}
    test(
        len(choices) == len(p.get("choices", []))
        and set(choices) == {z["key"] for z in m["zones"]},
        "scope",
    )
    if failures:
        return dict(checks=checks, failures=failures, passed=False, quality=0)
    cfg = b["split"]
    lim = b["limits"]
    level = m["zones"][0]["floor"]
    windows = np.array([w["xyz"] for w in m["receivers"][level]])
    columns = sh.union_all(
        [
            sh.from_wkt(x["wkt"])
            for x in m["elements"]
            if x["floor"] == level and x["kind"] == "COLUMN"
        ]
    )
    sources = []
    reservations = []
    detail = {}
    for z in m["zones"]:
        key = z["key"]
        v = choices[key]
        d, wet = unit(z, b)
        test([v["indoor"], v["outdoor"]] == d[:2], "equipment")
        prod = b["products"]["devices"][d[0]]
        bay = m["mounts"][key][v["mount"]]
        span, depth, hand = v["span_m"], v["depth_m"], v["sense"]
        test(
            type(v["mount"]) is int
            and v["mount"] >= 0
            and type(hand) is int
            and hand in (-1, 1)
            and any(span == s and low <= depth <= h for s, low, h in bay["depths"]),
            "service bay",
        )
        t = np.array(bay["along"])
        n = np.array([t[1], -t[0]])
        a = np.array(bay["anchor"])
        center = a - depth * n
        sx = center + t * span * hand * 0.5
        rx = 2 * center - sx
        poly = sh.from_wkt(z["wkt"])
        side = max(0.45, d[7] / 2000 + 0.075)
        aisle = sh.LineString([sx, rx]).buffer(max(0.51, side))
        route = sh.LineString([center, a - 0.15 * n]).buffer(0.22, cap_style="flat")
        test(
            poly.covers(aisle)
            and poly.buffer(0.005).covers(route)
            and not columns.intersects(aisle.union(route))
            and z["h"] - 0.44 >= lim["free_m"] - 1e-6,
            "indoor access",
        )
        width, thick, _ = np.array(prod["size_mm"]) / 1000
        out = cfg["back_from_inner_face_m"]
        if installation:
            out = v.get("setback_m", out)
            test(
                out in bay["setbacks_m"]
                and abs(round(depth * 200) - depth * 200) < 1e-6,
                "rack or setting grid",
            )
        top = z["z"] + z["h"]
        point = [*map(float, a + n * (out + thick / 2)), top - cfg["condenser_drop_m"]]
        half = width / 2 + cfg["access_side_m"]
        reserve = sh.LineString(
            [
                a + (cfg["back_from_inner_face_m"] - 0.20) * n,
                a + (out + thick + cfg["discharge_m"]) * n,
            ]
        ).buffer(half, cap_style="flat")
        test(
            all(prior.disjoint(reserve) for prior in reservations), "outdoor separation"
        )
        reservations.append(reserve)
        length = depth - side + out
        test(
            prod["min_m"] <= length <= prod["max_m"]
            and abs(0.22 - cfg["condenser_drop_m"]) <= prod["lift_m"],
            "line set",
        )
        run = depth - side + cfg["air_break_m"]
        bore = cfg["drain_bore_mm"] / 1000
        capacity = (
            math.pi
            * bore**2
            / 8
            * (bore / 4) ** (2 / 3)
            * math.sqrt(cfg["drain_grade"])
            * 3600000
            / cfg["manning_n"]
        )
        test(
            min(run, cfg["drain_grade"] - 0.01) > 0
            and z["h"] - 0.35 - run * cfg["drain_grade"] >= lim["free_m"]
            and capacity
            >= max(
                cfg["pump_design_lph"],
                wet * 3600 * cfg["drain_factor"] / b["loads"]["latent_heat"],
            ),
            "drain",
        )
        choice = v.get("terminal", "TMRA")
        offered = cfg.get(
            "terminal_models", ["TMRA", "TMS20"] if "ifc" in b else ["TMRA"]
        )
        if "terminal" in v or "terminal_models" in cfg:
            test(choice in offered and choice in ("TMRA", "TMS20"), "diffuser model")
        rows = None
        if choice == "TMS20":
            # Independently read F110 at 20 in module, 10 in neck. D minus
            # E gives the factory projection above the ceiling. Host plate
            # for this 254 mm side inlet is 274 mm square.
            rows = [
                [218, 2, 5, 7, 0.020, 10],
                [273, 3, 6, 10, 0.032, 10],
                [327, 4, 7, 11, 0.045, 17],
                [382, 4, 8, 14, 0.062, 20],
            ]
            if d[8] != 254 or z["h"] - 0.47175 < lim["free_m"] - 1e-6:
                test(False, "TMS20 neck or headroom")
                return dict(checks=checks, failures=failures, passed=False, quality=0)
            test(220 - (254 + 20) / 2 > (4.375 - 1.25) * 25.4, "plenum clearance")
            if "tms20" in b:
                test(b["tms20"]["rows"] == rows, "TMS20 data")
        loaded, trim, nominal, dirty = fan(d, span, b, test, alternative=rows)
        x, y, u, w = poly.bounds
        grid = np.array(
            [
                (i, j)
                for i in np.arange(x + 0.06, u, 0.12)
                for j in np.arange(y + 0.06, w, 0.12)
            ]
        )
        grid = grid[sh.within(sh.points(grid), poly)]
        dist = np.linalg.norm(grid - sx, axis=1)
        visible = sh.covered_by(
            sh.linestrings(np.stack([grid, np.tile(sx, (len(grid), 1))], axis=1)),
            poly.buffer(0.00001),
        )
        clean, filtered = [
            float(
                np.mean(
                    visible
                    & (
                        (np.round(dist * 1e6) <= round(rad * 1e6))
                        if installation
                        else (dist <= rad)
                    )
                )
            )
            for rad in (nominal, dirty)
        ]
        far = max(math.dist(sx, pt) for pt in poly.exterior.coords)
        test(
            clean >= lim["minimum_coverage"]
            and lim["min_t50_ratio"] <= nominal / far <= lim["max_t50_ratio"],
            "nominal reach",
        )
        ranges = np.linalg.norm(windows - point, axis=1)
        test(min(ranges) >= cfg["far_field_m"], "receiver distance")
        sources.append(
            10 ** ((prod["cooling_lwa"] - 11) / 10) * cfg["directivity"] / ranges**2
        )
        detail[key] = dict(
            supply=sx.tolist(),
            ret=rx.tolist(),
            outdoor=point,
            indoor=d[0],
            pair=d[1],
            lps=d[5],
            mm=d[8],
            loaded_lps=loaded,
            trim_pa=trim,
            clean=clean,
            filtered=filtered,
            run_m=run,
            length_m=length,
            score=15 * clean
            + 35 * filtered
            + 15 * min(1, dirty / far)
            + 15 * max(0, 1 - length / 10),
        )
        if installation:
            detail[key].update(far_m=far, t50_loaded_m=dirty, setback_m=out)
        if "terminal" in v or "terminal_models" in cfg:
            detail[key].update(terminal=choice, t50_m=nominal)
    peak = 10 * math.log10(max(sum(sources)))
    key = "all"
    test(peak <= cfg["window_dba"], "receiver")
    score = sum(v["score"] for v in detail.values()) / len(detail) + min(
        20, max(0, cfg["window_dba"] - peak)
    )
    return dict(
        passed=not failures,
        checks=checks,
        failures=failures,
        quality=score,
        worst_dba=peak,
        details=detail,
    )
