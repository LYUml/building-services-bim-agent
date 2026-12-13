"""Standalone reference. No import or call into the design or issue software."""

import math
import json
from pathlib import Path
import shapely as sh


def read(p):
    return json.loads(Path(p).read_bytes())


def close(x, y, tol=0.08):
    return type(x) in (int, float) and math.isfinite(x) and abs(x - y) <= tol


def expected(m, b):
    p = sh.Polygon(m["outline"])
    L, W = [2 * x for x in p.bounds[2:]]
    n = m["storeys"]
    h = m["height_m"] / n
    C = 2 if L <= 16 and p.area <= 230 else 4
    inside, moist, oa = b["profiles"][m["use"]]
    rows = {}
    for level in range(1, n + 1):
        accounted_area = accounted_facade = 0.0
        for j in range(C):
            # The extreme strips end at measured extent, including any small
            # residue from georeferencing. Never cut a facade off at nominal L/2.
            left = L * (j / C - 0.5) if j else p.bounds[0]
            right = L * ((j + 1) / C - 0.5) if j + 1 < C else p.bounds[2]
            cut = sh.box(left, -W, right, W)
            a = p.intersection(cut).area
            facade = 0.0
            for u, v in zip(m["outline"], m["outline"][1:]):
                x, X = sorted([u[0], v[0]])
                fraction = (
                    float(left <= x <= right)
                    if x == X
                    else max(0.0, min(X, right) - max(x, left)) / (X - x)
                )
                facade += h * fraction * math.dist(u, v)
            accounted_area += a
            accounted_facade += facade
            loss = b["u_floor"] * (level == 1) + b["u_roof"] * (level == n)
            mass = b["ach"] * h * a * b["rho"] / 3600
            coeff = (
                loss * a
                + mass * b["cp"]
                + facade * (b["u_wall"] + (b["u_glass"] - b["u_wall"]) * b["glazing"])
            )
            cool = (
                (b["summer_c"] - b["cool_c"]) * coeff
                + facade * b["glazing"] * b["solar_w_m2_glass"]
                + inside * a
            )
            wet = moist * a + b["latent_j_kg"] * mass * (b["summer_w"] - b["room_w"])
            heat = (b["heat_c"] - b["winter_c"]) * coeff
            demand = max(
                wet / ((b["room_w"] - b["supply_w"]) * b["latent_j_kg"]),
                heat / ((b["heat_supply_c"] - b["heat_c"]) * b["cp"]),
                cool / ((b["cool_c"] - b["supply_c"]) * b["cp"]),
            )
            q = 5 * math.ceil(
                max(demand * b["margin"] * 3600 / b["rho"], 3.6 * oa * a) / 5
            )
            rows[str(level) + str(j + 1)] = dict(
                cool_w=cool, wet_w=wet, heat_w=heat, q=q
            )
        if (
            abs(accounted_area - p.area) > 1e-6
            or abs(accounted_facade - p.length * h) > 1e-5
        ):
            raise ValueError("Reference missed area or exterior surface")
    return p, L, W, n, h, C, rows


def loss(b, q, d):
    diameter = d / 1000
    speed = (q / 900) / (math.pi * diameter**2)
    reynolds = speed * diameter / b["kinematic_viscosity"]
    inv = 7
    for _ in range(25):
        inv = -2 * math.log10(b["roughness_mm"] / d / 3.7 + 2.51 * inv / reynolds)
    dynamic = b["rho"] * speed**2 / 2
    return speed, dynamic / diameter / inv**2, dynamic * b["exit_k"]


def circuit(b, base, spec):
    p, L, W, n, h, C, rows = base
    shaft = spec["shaft_x"]
    stations = spec["stations"]
    q = [x["q"] for x in rows.values()]
    if (
        q != spec["flow"]
        or len(stations) != C
        or not stations[C // 2 - 1][0] < shaft < stations[C // 2][0]
    ):
        raise ValueError("Duty or station count")
    if (
        not p.covers(sh.box(shaft - 4.65, -2.9, shaft + 4.65, 2.9))
        or h - 1.32 < b["min_clear_m"]
    ):
        raise ValueError("Plant or headroom")
    for j, (x, y) in enumerate(stations):
        start = L * j / C - L / 2
        end = start + L / C
        if not (
            start + 0.55 <= x <= end - 0.55
            and 2.05 <= y <= W / 2 - 0.5
            and abs(x - shaft) >= 1.24
        ):
            raise ValueError("Station geometry")
        for sign in (-1, 1):
            zone = p.intersection(
                sh.box(
                    start if j else p.bounds[0],
                    min(0, sign * W),
                    end if j + 1 < C else p.bounds[2],
                    max(0, sign * W),
                )
            )
            if not p.covers(
                sh.box(x - 0.46, sign * y - 0.46, x + 0.46, sign * y + 0.46)
            ) or any(
                math.dist(t, (x, sign * y)) > b["terminal_distance_m"]
                for t in sh.get_coordinates(zone)
            ):
                raise ValueError("Reach or containment")
    cuts = {}

    def segment(key, length, role, quantity):
        if length < 0.14 - 1e-7:
            raise ValueError("Short spool")
        for d in sorted(b["duct_mm"]):
            v, grad, k = loss(b, quantity, d)
            if v <= b["velocity_ms"][role] and grad <= b["max_pa_m"]:
                if spec["mm"][key] != d or role == "runout" and d > 710:
                    raise ValueError("Diameter " + key)
                cuts[key] = length
                return k + length * grad
        raise ValueError("Size range")

    pressure = []
    for r, weather, fixed in zip("SE", ["DOA", "DEA"], b["unit_pa"]):
        common = segment(weather, 1.92, "weather", sum(q)) + fixed + b["terminal_pa"]
        worst = 0
        for i in range(n, 0, -1):
            common += segment(
                "V" + r + str(i), 0.79 if i == n else h - 1.08, "shaft", sum(q[: i * C])
            )
            for side in [range(C // 2 - 1, -1, -1), range(C // 2, C)]:
                running = common
                prev = shaft
                for j in side:
                    x, y = stations[j]
                    tag = r + str(i) + str(j + 1)
                    passing = sum(
                        q[(i - 1) * C + k]
                        for k in side
                        if abs(stations[k][0] - shaft) >= abs(x - shaft)
                    )
                    running += segment("M" + tag, abs(x - prev) - 1.08, "main", passing)
                    worst = max(
                        worst,
                        running
                        + segment("B" + tag, y - 1.77, "runout", q[(i - 1) * C + j]),
                    )
                    prev = x
        pressure.append(worst)
    if set(cuts) != set(spec["mm"]) or max(pressure) > b["fan_budget_pa"]:
        raise ValueError("Register or pressure")
    return sum(cuts.values()), pressure


def review(m, b, a, hashes):
    base = expected(m, b)
    expected_rows = base[-1]
    ref = [v["q"] for v in expected_rows.values()]
    tests = {}
    errors = []

    def test(k, op):
        try:
            tests[k] = bool(op())
        except (
            KeyError,
            TypeError,
            ValueError,
            IndexError,
            OverflowError,
            ArithmeticError,
        ) as exc:
            tests[k] = False
            errors.append(k + " " + str(exc)[:100])

    test(
        "identity",
        lambda: a["input_sha256"] == hashes and a["building"] == m["building"],
    )
    test("review", lambda: a["construction_approved"] is False and bool(a["review"]))
    test("order", lambda: [r["id"] for r in a["zones"]] == list(expected_rows))
    test("distribution", lambda: a["spec"]["flow"] == ref)
    for i, (key, exp) in enumerate(expected_rows.items()):
        test(
            "zone " + key,
            lambda: all(
                close(a["zones"][i][k], v, 0.5 if k != "q" else 0.001)
                for k, v in exp.items()
            ),
        )

    def valid(t):
        length, pa = circuit(b, base, t["spec"])
        return close(t["length_m"], length, 0.05) and all(
            close(x, y, 0.35) for x, y in zip(t["static_pa"], pa, strict=True)
        )

    test(
        "alternatives",
        lambda: len({x["spec"]["shaft_x"] for x in a["options"] if valid(x)}) >= 3
        and any(x["spec"] == a["spec"] for x in a["options"]),
    )
    chosen = []
    test("distribution network", lambda: not chosen.append(circuit(b, base, a["spec"])))
    q = sum(ref)
    mass = q * b["rho"] / 3600
    rate = mass * b["cp"]
    eps = b["ua_w_k"] / (rate + b["ua_w_k"])
    pl = a.get("plant", {})
    test("intake", lambda: close(pl["q"], q))
    test("recovery", lambda: close(pl["recovery"], eps, 0.0005))

    def enthalpy(t, w):
        return 1.006 * t + w * (2501 + 1.86 * t)

    temp = b["summer_c"] * (1 - eps) + b["cool_c"] * eps
    cool = mass * (enthalpy(temp, b["summer_w"]) - enthalpy(9.747, b["supply_w"]))
    test("coil", lambda: close(pl["cooling_coil_kw"], cool, 0.1 * mass))
    for i, r in enumerate(["supply", "extract"]):
        test(r + " static", lambda: close(pl["static_pa"][i], chosen[0][1][i], 0.35))
        test(
            r + " input",
            lambda: close(
                pl["fan_electric_kw"][i],
                chosen[0][1][i] * q / (b["fan_eff"] * 3600000),
                0.01,
            ),
        )
    for case, e in [("heating_coil_kw", eps), ("frost_bypass_heat_kw", 0)]:
        test(
            case,
            lambda: close(
                pl[case],
                rate
                * (
                    b["heat_supply_c"]
                    - b["winter_c"]
                    - e * (b["heat_c"] - b["winter_c"])
                )
                / 1000
                - chosen[0][1][0] * q / (b["fan_eff"] * 3600000),
                0.055,
            ),
        )
    return dict(
        passed=sum(tests.values()),
        checks=len(tests),
        failures=[k for k in tests if not tests[k]],
        errors=errors,
        length_m=round(chosen[0][0], 4) if chosen else None,
        static_pa=chosen[0][1] if chosen else None,
        all_pass=all(tests.values()),
    )
