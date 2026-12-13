"""Independent implementation. No BSA imports and no mapping file."""

import json
import math
import numpy as np
import shapely as geom


def read(path):
    return json.loads(path.read_bytes().decode("utf-8-sig"))


def review(m, b, p, hashes):
    issues = []
    checks = 0

    def test(ok, name):
        nonlocal checks
        checks += 1
        if not ok:
            issues.append(name)

    test(
        p.get("building") == m["building"] and p.get("input_sha256") == hashes,
        "identity",
    )
    test(p.get("construction_approved") is False and bool(p.get("review")), "release")
    zones = m["zones"]
    rows = p.get("rooms", [])
    values = {q["key"]: q for q in rows}
    test(len(zones) == len(rows) and set(values) == {z["key"] for z in zones}, "scope")
    design = b["loads"]
    lim = b["limits"]
    metrics = []
    for z in zones:
        key = z["key"]
        if key not in values:
            for tag in ("loads", "pair", "position", "air", "coverage", "reach"):
                test(False, key + " " + tag)
            continue
        r = values[key]

        def close(a, t=0.01):
            return all(
                type(r[k]) in (float, int) and abs(r[k] - v) <= t for k, v in a.items()
            )

        a = z["net_area_m2"]
        g = z["glass_m2"]
        h = z["h"]
        vent = design["rho"] * design["ach"] * a * h / 3600
        loss = math.fsum(
            [
                z["facade_m"] * h * design["wall"],
                g * (design["glass"] - design["wall"]),
                vent * design["cp"],
                a * design["base"] * int(z["base"]),
                a * design["roof"] * int(z["roof"]),
            ]
        )
        wet = (
            design["latent_heat"] * design["delta_w"] * vent + a * design["latent_w_m2"]
        )
        dry = (
            design["solar_glass_w_m2"] * g
            + design["internal_w_m2"] * a
            + (design["hot_c"] - design["cool_c"]) * loss
        )
        heat = (design["heat_c"] - design["cold_c"]) * loss
        test(
            r["room"] == z["id"]
            and close(
                dict(sensible_w=dry, latent_w=wet, heating_w=heat, cooling_w=wet + dry),
                1,
            ),
            key + " loads",
        )
        u = min(
            (
                x
                for x in b["devices"]
                if min(x[4] / heat, x[3] / dry, (x[2] - x[3]) / wet, x[2] / (wet + dry))
                >= design["margin"]
            ),
            key=lambda x: x[2],
        )
        test(
            [r["indoor"], r["outdoor"]] == u[:2]
            and close(dict(q_lps=u[5], diameter_mm=u[8])),
            key + " pair",
        )
        p0 = geom.from_wkt(z["wkt"])
        x, y, i, j = r["coords"]
        run = geom.LineString([(x, y), (i, j)])
        span = run.length
        test(
            1.71999 <= span <= 2.32001
            and h - 0.44 >= lim["free_m"] - 1e-6
            and p0.contains(run)
            and p0.boundary.distance(run) >= max(0.51, u[7] * 0.0005 + 0.075) - 1e-6,
            key + " position",
        )
        curve = np.array(b["tmra"][str(u[8])]).T
        cfm = u[5] / 0.4719474432
        reach = 0.3048 * np.interp(cfm, curve[0], curve[1])
        v = 4000 * u[5] / (math.pi * u[8] ** 2)
        drop = (
            lim["return_pa"]
            + 249.08891 * np.interp(cfm, curve[0], curve[2])
            + design["rho"]
            * v
            * v
            * 0.5
            * (lim["k"] + 1000 * (span - 1.42) * lim["friction_factor"] / u[8])
        )
        test(
            curve[0][0] <= cfm <= curve[0][-1]
            and v <= lim["maximum_speed"]
            and drop <= u[6]
            and close(dict(t50_m=reach))
            and close(dict(external_pa=drop), 0.1),
            key + " air",
        )
        x1, y1, x2, y2 = p0.bounds
        point = geom.Point(x, y)
        safe = p0.buffer(1e-5)
        geom.prepare(safe)
        grid = [
            (xx, yy)
            for xx in np.arange(x1 + 0.06, x2, 0.12)
            for yy in np.arange(y1 + 0.06, y2, 0.12)
            if geom.contains_xy(p0, xx, yy)
        ]
        cov = sum(
            math.dist((x, y), c) <= reach and safe.covers(geom.LineString([(x, y), c]))
            for c in grid
        ) / len(grid)
        ratio = reach / max(point.distance(geom.Point(c)) for c in p0.exterior.coords)
        test(close(dict(coverage=cov, throw_ratio=ratio), 0.005), key + " coverage")
        test(
            cov >= lim["minimum_coverage"]
            and lim["min_t50_ratio"] <= ratio <= lim["max_t50_ratio"],
            key + " reach",
        )
        metrics.append([span - 1.42, cov, drop, ratio])
    return dict(
        passed=not issues,
        checks=checks,
        failures=issues,
        rooms=len(zones),
        duct_m=sum(v[0] for v in metrics),
        mean_coverage=sum(v[1] for v in metrics) / len(zones),
        max_pa=max((v[2] for v in metrics), default=None),
    )
