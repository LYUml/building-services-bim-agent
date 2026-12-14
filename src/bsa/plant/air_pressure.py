"""Four-port balanced ventilation pressure replay on verified round duct trees."""

from collections import defaultdict
import math

from bsa.field.routes import section
from . import continuity, wenta


def validate(cfg):
    if (
        not isinstance(cfg, dict)
        or not isinstance(cfg.get("basis"), str)
        or not cfg["basis"].strip()
    ):
        raise ValueError("Pressure replay needs a traceable project basis")
    for key in ("equipment", "families", "k", "velocity_ms"):
        if not isinstance(cfg.get(key), dict) or (key != "families" and not cfg[key]):
            raise ValueError("Missing or invalid pressure input " + key)
    if any(
        not isinstance(k, str)
        or not k.strip()
        or v not in ("bend", "transition", "tee")
        for k, v in cfg["families"].items()
    ):
        raise ValueError("Classify fittings as bend, transition or tee")
    if not all(
        isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip()
        for k, v in cfg["equipment"].items()
    ):
        raise ValueError("Name each unit and selected cabinet")
    for k in ("rho", "kinematic_viscosity", "max_pa_m", "fan_eff"):
        wenta.number(cfg.get(k), k, positive=True)
    if cfg["fan_eff"] > 1:
        raise ValueError("Fan efficiency must be a fraction")
    for k in ("roughness_mm", "fan_reserve_pa", "terminal_pa"):
        wenta.number(cfg.get(k), k)
    for k in ("feed", "weather", "main", "terminal", "bend", "transition"):
        wenta.number(cfg["k"].get(k), k)
    for k in ("weather", "main", "runout"):
        wenta.number(cfg["velocity_ms"].get(k), k, positive=True)
    if not isinstance(cfg.get("unit_pa"), list) or len(cfg["unit_pa"]) != 2:
        raise ValueError("Supply and extract cabinet losses required")
    for q in cfg["unit_pa"]:
        wenta.number(q, "cabinet loss")
    if not isinstance(cfg.get("units"), list) or not cfg["units"]:
        raise ValueError("Missing ventilation catalogue")
    found = set()
    for row in cfg["units"]:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("id"), str)
            or not row["id"].strip()
            or row["id"] in found
        ):
            raise ValueError("Unique cabinet references required")
        found.add(row["id"])
        wenta.number(row.get("limits_m3h"), "catalogue limit", positive=True)
        curves = row.get("fan_curves")
        if (
            not isinstance(curves, dict)
            or curves.get("basis") != "design_path_pa"
            or any(
                not isinstance(v, str) or not v.strip()
                for v in (curves.get("source"), row.get("source"), row.get("basis"))
            )
        ):
            raise ValueError(
                "Need fan and equipment sources on a design-path pressure basis"
            )
        for side in ("S", "E"):
            points = curves.get(side)
            if not isinstance(points, list) or any(
                not isinstance(p, list) or len(p) != 2 for p in points
            ):
                raise ValueError("Expected [m3/s, Pa] fan points")
            wenta.margin(points, 0, 0)
    if not set(cfg["equipment"].values()) <= found:
        raise ValueError("Unlisted ventilation unit")


def speed_ratio(curve, flow, required):
    """Ideal similarity at fixed density on the supported part of a falling curve."""
    wenta.number(flow, "fan flow", positive=True)
    headroom = wenta.margin(curve, flow, required)
    if any(a[1] < b[1] for a, b in zip(curve, curve[1:])):
        raise ValueError("Check increasing fan pressure or stall region")
    if headroom is None or headroom < 0:
        return None
    low, high = flow / curve[-1][0], 1.0
    if low**2 * curve[-1][1] > required + 1e-9:
        # A still slower speed would require extrapolation beyond the last point.
        return None
    for _ in range(52):
        speed = (low + high) / 2
        scaled = min(curve[-1][0], flow / speed)
        pressure = wenta.margin(curve, scaled, 0) * speed**2
        if pressure < required:
            low = speed
        else:
            high = speed
    return high


def _leg(key, items, ports, cfg):
    uid, number = key
    e = items[uid]
    p = ports[key]
    mark = e["mark"]
    if p["shape"] != "Round":
        raise ValueError(f"{mark} / pressure basis covers round ducts only")
    if e["role"] == "DuctCurves":
        length = wenta.number(
            e.get("length_m"), "straight length " + str(mark), positive=True
        )
        kind = "duct"
    elif e["role"] == "DuctFitting":
        kind = cfg["families"].get(e["family"])
        if kind not in ("bend", "transition", "tee") or len(e["connectors"]) != (
            3 if kind == "tee" else 2
        ):
            raise ValueError(f"{mark} / unclassified fitting {e['family']}")
        length = 0.0
    else:
        raise ValueError(f"{mark} / unsupported air passage in pressure trace")
    return dict(
        mark=mark,
        id=e["id"],
        port=number,
        kind=kind,
        diameter_mm=p["diameter_mm"],
        length_m=length,
    )


def losses(keys, items, ports, values, cfg, weather):
    # Traversal starts at equipment even for the extract side. Loss coefficients
    # use the port on the terminal side, including the outlet of a tee on supply.
    legs = [_leg(k, items, ports, cfg) for k in keys[1:-1]]
    if not legs or legs[0]["kind"] != "duct" or legs[-1]["kind"] != "duct":
        raise ValueError("Need straight connections at both ends of a ventilation path")
    last_tee = max((i for i, e in enumerate(legs) if e["kind"] == "tee"), default=-1)
    if weather and last_tee >= 0:
        raise ValueError("Only one unbranched weather connection per fan is supported")
    failures = []
    for i, (leg, key) in enumerate(zip(legs, keys[1:-1])):
        kind = leg["kind"]
        rate = values[key]
        speed, dyn, grad, method = section(rate, leg["diameter_mm"], False, cfg)
        k = 0.0
        if i == 0:
            k = cfg["k"]["weather" if weather else "feed"]
        if kind == "tee":
            k = cfg["k"]["terminal" if i == last_tee else "main"]
        elif kind != "duct":
            k = cfg["k"][kind]
        if not weather and last_tee == -1 and i == len(legs) - 1:
            k += cfg["k"]["terminal"]
        group = (
            "weather"
            if weather
            else (
                "runout"
                if (i >= last_tee >= 0 or last_tee < 0 and i == len(legs) - 1)
                else "main"
            )
        )
        if (
            speed > cfg["velocity_ms"][group]
            or kind == "duct"
            and grad > cfg["max_pa_m"]
        ):
            failures.append(
                dict(
                    mark=leg["mark"],
                    element=leg["id"],
                    velocity_ms=speed,
                    limit_ms=cfg["velocity_ms"][group],
                    gradient_pa_m=grad,
                    limit_pa_m=cfg["max_pa_m"],
                )
            )
        leg.update(
            m3h=rate,
            velocity_ms=speed,
            method=method,
            gradient_pa_m=grad,
            k=k,
            local_pa=k * dyn,
            friction_pa=grad * leg["length_m"],
        )
    friction = math.fsum(r["friction_pa"] for r in legs)
    local = math.fsum(r["local_pa"] for r in legs)
    return dict(
        legs=legs,
        friction_pa=friction,
        local_pa=local,
        duct_pa=friction + local,
        limits=failures,
    )


def _fan(paths, weather, cfg, side, flow):
    shared = weather["duct_pa"] + cfg["terminal_pa"] + cfg["unit_pa"]["SE".index(side)]
    critical = max(sorted(paths), key=lambda k: paths[k]["duct_pa"])
    clean = shared + paths[critical]["duct_pa"]
    loaded = clean + cfg["fan_reserve_pa"]
    for row in paths.values():
        row["balance_pa"] = paths[critical]["duct_pa"] - row["duct_pa"]
        row["balance_zeta"] = wenta.balancing_zeta(
            clean, shared + row["duct_pa"], row["legs"][-1]["velocity_ms"], cfg["rho"]
        )
    return dict(
        q_m3s=flow,
        paths=paths,
        weather=weather,
        critical=critical,
        clean_pa=clean,
        loaded_pa=loaded,
        unit_pa=cfg["unit_pa"]["SE".index(side)],
        terminal_pa=cfg["terminal_pa"],
        reserve_pa=cfg["fan_reserve_pa"],
        fan_w=wenta.power_w(flow, loaded, cfg["fan_eff"]),
        damper_verified=False,
    )


def _select(cfg, selected, sides):
    options = []
    first = {}
    for side, row in sides.items():
        index = wenta.pick_fan(
            [u["fan_curves"][side] for u in cfg["units"]],
            row["q_m3s"],
            row["loaded_pa"],
        )
        first[side] = None if index is None else cfg["units"][index]["id"]
    for unit in cfg["units"]:
        checks = {}
        for side, row in sides.items():
            q = row["q_m3s"]
            required = row["loaded_pa"]
            curve = unit["fan_curves"][side]
            margin = wenta.margin(curve, q, required)
            speed = speed_ratio(curve, q, required)
            ok = (
                q * 3600 <= unit["limits_m3h"] + continuity.DUTY_TOLERANCE
                and speed is not None
                and margin is not None
                and margin >= 0
            )
            checks[side] = dict(margin_pa=margin, speed_ratio=speed, supported=ok)
        options.append(
            dict(
                id=unit["id"],
                source=unit["source"],
                basis=unit["basis"],
                checks=checks,
                feasible=all(v["supported"] for v in checks.values()),
            )
        )
    viable = [o["id"] for o in options if o["feasible"]]
    return dict(
        selected=selected,
        first_curve_with_headroom=first,
        choices=options,
        feasible=selected in viable,
        alternative=viable[0] if viable and selected not in viable else None,
    )


def compare(scheduled, reopened):
    if (
        not reopened["observed"]
        or not reopened["supported"]
        or scheduled["observed"]
        or not scheduled["supported"]
        or scheduled["equipment"].keys() != reopened["equipment"].keys()
    ):
        raise ValueError("Reopened fan and duct checks need review")
    for mark, unit in scheduled["equipment"].items():
        actual = reopened["equipment"][mark]
        for side, row in unit["sides"].items():
            live = actual["sides"][side]
            if (
                live["critical"] != row["critical"]
                or live["weather"]["mark"] != row["weather"]["mark"]
                or abs(live["weather"]["duct_pa"] - row["weather"]["duct_pa"]) > 0.01
                or abs(live["q_m3s"] - row["q_m3s"]) * 3600 > continuity.DUTY_TOLERANCE
                or live["paths"].keys() != row["paths"].keys()
                or abs(live["loaded_pa"] - row["loaded_pa"]) > 0.01
                or abs(live["fan_w"] - row["fan_w"]) > 0.01
                or any(
                    abs(p["duct_pa"] - live["paths"][k]["duct_pa"]) > 0.01
                    for k, p in row["paths"].items()
                )
            ):
                raise ValueError(
                    f"{mark} / {side} / pressure replay differs from the scheduled design"
                )


def evaluate(capture, plan, rows, cfg, *, observed):
    validate(cfg)
    items = {e["unique_id"]: e for e in capture["elements"]}
    ports = plan["ports"]
    values = {
        k: (ports[k].get("flow_m3h") if observed else q * 3.6)
        for k, q in plan["targets"].items()
    }
    result = {}
    for mark, selected in cfg["equipment"].items():
        ends = defaultdict(list)
        for key, t in rows.items():
            if t["equipment"] == mark:
                ends[t["service"]].append(key)
        if (
            set(ends) != {"supply", "extract", "intake", "discharge"}
            or len(ends["intake"]) != 1
            or len(ends["discharge"]) != 1
        ):
            raise ValueError(
                mark + " / pressure model requires dedicated balanced ventilation"
            )
        sides = {}
        violations = []
        for side, service, external in (
            ("S", "supply", "intake"),
            ("E", "extract", "discharge"),
        ):
            roots = set()
            paths = {}
            for terminal in ends[service] + ends[external]:
                keys = plan["routes"][terminal]
                for key in keys:
                    wenta.number(
                        values[key],
                        mark + " / " + terminal + " / airflow",
                        positive=True,
                    )
                row = losses(
                    keys, items, ports, values, cfg, terminal in ends[external]
                )
                violations.extend(row["limits"])
                if terminal in ends[service]:
                    roots.add(keys[0])
                    paths[terminal] = row
                else:
                    weather = row
                    weather["mark"] = terminal
                    outside = values[keys[0]]
            flow = math.fsum(values[plan["routes"][k][-1]] for k in paths)
            if (
                len(roots) != 1
                or abs(flow - outside) > continuity.DUTY_TOLERANCE
                or abs(flow - values[next(iter(roots))]) > continuity.DUTY_TOLERANCE
            ):
                raise ValueError(mark + " / ventilation fan volumes do not reconcile")
            sides[side] = _fan(paths, weather, cfg, side, flow / 3600)
        if (
            abs(sides["S"]["q_m3s"] - sides["E"]["q_m3s"]) * 3600
            > continuity.DUTY_TOLERANCE
        ):
            raise ValueError(mark + " / dedicated ventilation sides do not balance")
        selection = _select(cfg, selected, sides)
        result[mark] = dict(
            sides=sides,
            selection=selection,
            limits=violations,
            supported=selection["feasible"] and not violations,
        )
    return dict(
        equipment=result,
        observed=observed,
        basis=cfg["basis"],
        supported=all(e["supported"] for e in result.values()),
        scope="Design pressure based on captured straight duct lengths, project allowances and fan similarity. Damper settings, equipment ratings, measured airflow and electrical input require independent verification.",
    )
