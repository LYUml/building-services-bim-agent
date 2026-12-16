"""Steady branch response to a loaded filter before and after a speed reset."""

import math
from collections import Counter

from . import pressure, wenta

# Numerical closure limits, not tolerances for balancing or site measurements.
HEAD_PA = 1e-6
FLOW_M3H = 1e-5


def _fan_head(curve, q, speed):
    scaled = q / (3600 * speed)
    lo, hi = curve[0][0], curve[-1][0]
    if not lo - 1e-12 <= scaled <= hi + 1e-12:
        raise ValueError("Operating point outside the fan curve")
    return speed**2 * wenta.margin(curve, min(hi, max(lo, scaled)), 0)


def _tree(source, plan, key, rates):
    """Rebuild losses at these flows, including common runs only once."""
    design = plan["pressure"][key]["final"]
    cfg = source["circuits"][key]
    node = plan["nodes"]
    runs = Counter()
    for mark, path in design["paths"].items():
        for run in path:
            runs[run] += rates[mark]
    drops = {}
    for mark, volume in runs.items():
        duct = plan["ducts"][mark]
        options = dict(source["limits"], exit_k=cfg["ducts"][mark]["k"])
        drops[mark] = pressure.resized(dict(duct, q=volume), duct["mm"], options)["pa"]
    total = math.fsum(rates[mark] for mark in design["paths"])
    common = cfg["fixed_pa"] * (total / design["q_m3h"]) ** 2
    heads = {}
    for mark, path in design["paths"].items():
        n = node[mark]
        q = rates[mark]
        square = (q / n["duty_m3h"]) ** 2
        loss = n["loss_pa"] * square
        if "loss_curve" in n:
            loss = wenta.interpolate(n["loss_curve"]["points"], q)
            if loss is None:
                raise ValueError("Operating point outside terminal curve at " + mark)
        heads[mark] = (
            common
            + math.fsum(drops[k] for k in path)
            + design["balance_pa"][mark] * square
            + loss
        )
    return dict(path_pa=heads, q_m3h=total, duct_m3h=dict(runs))


def _response(source, plan, tag, fan):
    keys = fan["circuits"]
    spec = source["fans"][tag]["options"][fan["selected"]]
    curve = spec["curve"]
    clean = fan["clean"]["speed_ratio"]
    extra = fan["added_filter_pa"]
    nominal = fan["q_m3h"]
    sides = {k: plan["pressure"][k]["final"] for k in keys}
    ends = sorted(mark for side in sides.values() for mark in side["paths"])
    targets = {m: plan["nodes"][m]["duty_m3h"] for m in ends}
    heads = [v["required_pa"] for v in sides.values()]
    base = math.fsum(heads)

    def state(rates, q, speed, load, side_pa):
        duty = _fan_head(curve, q, speed)
        drag = load * (q / nominal) ** 2
        pressure_error = [math.fsum(side_pa) + drag - duty]
        flow_error = []
        evidence = {}
        for k, reference in zip(keys, side_pa, strict=True):
            tree = _tree(source, plan, k, rates)
            pressure_error.extend(h - reference for h in tree["path_pa"].values())
            flow_error.append(tree["q_m3h"] - q)
            evidence[k] = tree
        point = dict(
            q_m3h=q,
            speed_ratio=speed,
            fan_pa=duty,
            filter_pa=drag,
            max_head_error_pa=max(map(abs, pressure_error)),
            max_flow_error_m3h=max(map(abs, flow_error)),
            electric_w=wenta.power_w(q / 3600, duty, spec["efficiency"]),
            terminal_m3h=rates,
            circuits=evidence,
        )
        return point, [p / base for p in pressure_error] + [
            v / nominal for v in flow_error
        ]

    def closed(point):
        return (
            point["max_head_error_pa"] <= HEAD_PA
            and point["max_flow_error_m3h"] <= FLOW_M3H
        )

    result = dict(
        field_verified=False,
        status="pending",
        boundary="series" if len(keys) == 2 else "fixed_plenum",
        model="Independent fan boundary. Fixed balancing resistances. Quadratic common losses and end allowances without curves. No room pressure feedback.",
    )
    for label, load in (("clean", 0), ("reset", extra)):
        mode = fan["clean" if label == "clean" else "loaded"]
        replay, _ = state(targets, nominal, mode["speed_ratio"], load, heads)
        if (
            not closed(replay)
            or abs(mode["electric_w"] - replay["electric_w"]) > 1e-6
            or abs(mode["pressure_pa"] - replay["fan_pa"]) > HEAD_PA
            or replay["electric_w"] > spec["input_limit_w"] + 1e-7
        ):
            raise ValueError("Controlled fan and terminal paths disagree at " + tag)
        result[label] = replay

    if extra == 0:
        return dict(
            result,
            status="no_increment",
            unchanged_speed=result["clean"],
            retained=dict.fromkeys(ends, 1.0),
            input_over_limit=False,
        )

    # The fan sees the same total volume as each tree in series. Branches
    # share ducts, not necessarily their fraction of the original flow.
    # The added common resistance only reduces flow in passive radial trees.
    # Constrain the numerical search to the supported part of each curve.
    lower = []
    for mark in ends:
        node = plan["nodes"][mark]
        minimum = node["loss_curve"]["points"][0][0] if "loss_curve" in node else 0
        lower.append(max(1e-8, minimum / targets[mark]))
        if lower[-1] >= 1:
            return dict(
                result, reason="Terminal curve starts at design flow", limited_by=mark
            )
    lower.append(max(1e-8, curve[0][0] * clean * 3600 / nominal))
    if lower[-1] >= 1:
        return dict(result, reason="Fan curve starts at design flow", limited_by=tag)

    def unpack(x):
        rates = {}
        for i, m in enumerate(ends):
            q = float(x[i]) * targets[m]
            node = plan["nodes"][m]
            if "loss_curve" in node:
                q = max(q, node["loss_curve"]["points"][0][0])
            rates[m] = q
        q = float(x[len(ends)]) * nominal
        side_pa = [float(r) * base for r in x[-len(keys) :]]
        return state(rates, q, clean, extra, side_pa)

    start = math.sqrt(base / (base + extra))
    from scipy.optimize import least_squares

    seed = [max(start, r) for r in lower] + [h / base * start**2 for h in heads]
    lower += [0.0] * len(keys)
    fit = least_squares(
        lambda x: unpack(x)[1],
        seed,
        bounds=(lower, 1.0),
        ftol=1e-13,
        xtol=1e-13,
        gtol=1e-13,
        max_nfev=160,
    )
    point, _ = unpack(fit.x)
    if not fit.success or not closed(point):
        at_bound = [
            m for n, m in enumerate([*ends, tag]) if fit.x[n] <= lower[n] + 1e-7
        ]
        return dict(
            result,
            reason="No verified intersection in range",
            bounds=at_bound,
            max_head_error_pa=point["max_head_error_pa"],
            max_flow_error_m3h=point["max_flow_error_m3h"],
        )
    retained = {m: point["terminal_m3h"][m] / targets[m] for m in ends}
    return dict(
        result,
        status="solved",
        unchanged_speed=point,
        retained=retained,
        worst=min(retained, key=retained.get),
        input_over_limit=point["electric_w"] > spec["input_limit_w"] + 1e-7,
    )


def check(source, plan, tag, fan):
    """Enforce requested delivery before reset on all connected branches."""
    response = _response(source, plan, tag, fan)
    limit = source["fans"][tag].get("minimum_retained_fraction")
    if limit is not None:
        if response["status"] == "pending":
            raise ValueError(
                "Unverified filter response at " + tag + " / " + response["reason"]
            )
        if response["input_over_limit"]:
            raise ValueError("Electrical limit before speed reset at " + tag)
        retained = response["retained"]
        end = min(retained, key=retained.get)
        if retained[end] < limit - 1e-9:
            raise ValueError(
                f"Filter retention at {tag} / {end} {retained[end]:.4%} below {limit:.4%}"
            )
    return response


def evaluate(source, plan):
    """Run once on issued sections after coordination and any resizing."""
    if "fans" in plan:
        plan["filter_response"] = {
            tag: check(source, plan, tag, fan)
            for tag, fan in sorted(plan["fans"].items())
        }
    return plan
