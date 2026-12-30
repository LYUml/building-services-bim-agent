"""Size shared-air room branches against the scoped architecture and catalogue limits."""

from collections import Counter
import json
import math
from pathlib import Path

import numpy as np
import shapely as sh

from bsa.field import spaces
from bsa.air_coverage import throw_grid
from bsa.roomair import thermal_loads, survey
from bsa.split_system import ifc_survey, room_scope, terminals
from bsa.split_system.performance import CFM, lookup
from .wenta import number

PANELS = {
    "OMNI8": json.loads(Path(__file__).with_name("omni8.json").read_bytes()),
    "OMNI10": terminals.OMNI24,
}


def intake(data, b):
    if "shared_air" not in b or "room_program" not in b or b.get("split"):
        raise ValueError("Specify a shared air brief and room programme")
    scope, report = room_scope.classify(data, b)
    if report["issues"]:
        raise ValueError("Unresolved room selection " + str(report["issues"][:3]))
    model = ifc_survey.architecture(data, b, scope)
    room_scope.record_envelope(model, report)
    levels = survey.prepare(model, b, scoped=True)
    if len(levels) != 1:
        raise ValueError("Select one occupied floor for shared air")
    model.update(zones=survey.flatten(levels), ifc_scope=report)
    ifc_survey.verify_glazing(data, model)
    return model, levels[0]


def conditions(b):
    a = b["shared_air"]
    p = b["loads"]
    for field in [
        "pressure_pa",
        "fan_eff",
        "roughness_mm",
        "kinematic_viscosity",
        "max_pa_m",
        "terminal_spacing_m",
        "return_pa",
        "terminal_pa",
        "terminal_nc",
        "step_lps",
        "minimum_weather_spacing_m",
        "peak_tolerance_k",
        "opening_margin_m",
        "opening_head_m",
        "clearance_m",
    ]:
        number(a[field], field, positive=True)
    for field in ["cp", "rho", "latent_heat", "delta_w", "margin"]:
        number(p[field], field, positive=True)
    for field in [
        "wall",
        "glass",
        "roof",
        "base",
        "ach",
        "internal_w_m2",
        "solar_glass_w_m2",
        "latent_w_m2",
    ]:
        number(p[field], field)
    if not (
        a["availability"].strip()
        and 0 < a["fan_eff"] <= 1
        and p["margin"] >= 1
        and 0 < a["supply_w"] < a["room_w"]
        and p["cold_c"] < p["heat_c"] <= p["cool_c"] < p["hot_c"]
        and a["heat_supply_c"] > p["heat_c"]
        and a["design_supply_c"]
        and all(0 < t < p["cool_c"] for t in a["design_supply_c"])
        and len(a["unit_pa"]) == 2
        and a["step_lps"] >= 1
        and a["duct_mm"]
        and all(0 < d <= 1000 for d in a["duct_mm"])
    ):
        raise ValueError("Inconsistent shared air project limits")
    return dict(
        a,
        rho=p["rho"],
        cp=p["cp"],
        free_m=b["limits"]["free_m"],
        summer_w=a["room_w"] + p["delta_w"],
        summer_c=p["hot_c"],
        winter_c=p["cold_c"],
        cool_c=p["cool_c"],
        heat_c=p["heat_c"],
    )


def groups(rooms):
    """Collect aligned neighbouring bays. An internal break cannot be jumped."""
    bands = {}
    for room in rooms:
        p = spaces.polygon(room)
        x, y, u, v = p.bounds
        if (
            p.symmetric_difference(sh.box(x, y, u, v)).area > 1e-6
            or u - x < 2.5
            or v - y < 4.35
        ):
            raise ValueError(
                "Check aligned rectangular service envelope " + room["key"]
            )
        bands.setdefault((round(y, 4), round(v, 4)), []).append(room)
    for _, band in sorted(bands.items()):
        row = []
        for room in sorted(band, key=lambda r: spaces.polygon(r).bounds[0]):
            if row:
                gap = spaces.polygon(room).bounds[0] - spaces.polygon(row[-1]).bounds[2]
                if gap < 0.03:
                    raise ValueError("Unresolved room separation " + room["key"])
                if gap > 0.5:
                    yield row
                    row = []
            row.append(room)
        yield row


def exposed(room, index):
    x = spaces.polygon(room).bounds[index]
    return any(
        e["out"]
        and all(abs(e[key][0] - x) < 0.001 for key in ("a", "b"))
        and e["length"] > 4
        for e in room["edges"]
    )


def partitions(row):
    left = exposed(row[0], 0)
    right = exposed(row[-1], 2)
    for j in range(len(row) + 1):
        if (j and not left) or (j < len(row) and not right):
            continue
        yield [
            (sign, part) for sign, part in ((1, row[:j]), (-1, row[j:][::-1])) if part
        ]


def rate(room, b, air, temp):
    duty = thermal_loads.duty(room, b, central_outdoor=True)
    p = b["loads"]
    scale = 1000 * p["margin"] / p["rho"]
    limits = dict(
        cooling=scale * duty["sensible_w"] / p["cp"] / (p["cool_c"] - temp),
        heating=scale
        * duty["heating_w"]
        / p["cp"]
        / (air["heat_supply_c"] - p["heat_c"]),
        moisture=scale
        * duty["latent_w"]
        / p["latent_heat"]
        / (air["room_w"] - air["supply_w"]),
        outdoor=duty["program"]["outdoor_lps"],
    )
    return duty, limits


def terminal(name, lps):
    ref = PANELS[name]
    table = ref["rows"]
    cfm = lps / CFM
    mm = round(ref["inches"]["B"] * 25.4, 4)
    t50 = lookup(table, cfm, 3) * 0.3048
    return dict(
        model=name,
        mm=mm,
        flow_lps=lps,
        throw_m=t50,
        nc_bound=next(row[5] for row in table if row[0] >= cfm),
        face_pa=lookup(table, cfm, 4) * 249.08891,
        speed=lps * 0.001 / (math.pi * (0.0005 * mm) ** 2),
    )


def layout(room, air, b, temp, *, floor_lps=0, screen=None):
    duty, demands = rate(room, b, air, temp)
    lo = max(demands.values())
    limits = b["limits"]
    p = spaces.polygon(room)
    x, y, u, v = p.bounds
    grid = throw_grid(p) if screen is None else screen.points
    step = air["step_lps"]
    # Keep the supply towards the centre and the extract near the inner main.
    # For a column in the service band, test extra offsets in both directions.
    candidates = []
    rejects = set()
    blocked = Counter()
    comparisons = {}
    biases = (0.0, -0.16, 0.16)
    if screen is not None:
        biases += (-0.32, 0.32, -0.48, 0.48, -0.64, 0.64, -0.80, 0.80)
    for n in range(1, min(4, math.floor((u - x) / 2.5)) + 1):
        width = (u - x) / n
        for bias in biases:
            outlets = [
                [round(x + width * (j + 0.5) + bias, 6), round((v + y) / 2 - 0.18, 6)]
                for j in range(n)
            ]
            extracts = [
                [
                    round(sx + (0.79 if bias <= 0 else -0.79), 6),
                    round((v + y) / 2 + 0.87, 6),
                ]
                for sx, sy in outlets
            ]
            if min(math.dist(s, e) for s in outlets for e in extracts) < air[
                "terminal_spacing_m"
            ] or any(
                not p.contains(sh.Point(pt))
                or sh.Point(pt).distance(p.boundary)
                < max(0.49, limits["terminal_wall_m"])
                for pt in outlets + extracts
            ):
                rejects.add("terminal separation")
                continue
            distances = (
                screen.nearest(outlets)
                if screen is not None
                else np.min(
                    [np.hypot(grid[:, 0] - sx, grid[:, 1] - sy) for sx, sy in outlets],
                    axis=0,
                )
            )
            far = max(math.hypot(width / 2 + abs(bias), 0.5 * (v - y) + 0.18), 0.01)
            for name, ref in PANELS.items():
                if screen is not None:
                    comparison = comparisons.setdefault(
                        f"{n} x {name}",
                        dict(locations=0, clear=0, best_coverage=None, qualified=0),
                    )
                    comparison["locations"] += 1
                    gap = screen.clearance(
                        outlets,
                        extracts,
                        25.4 * ref["inches"]["A"],
                        25.4 * ref["inches"]["B"],
                    )
                    if gap < screen.gap - 1e-7:
                        blocked["column clearance"] += 1
                        rejects.add("column clearance")
                        continue
                    comparison["clear"] += 1
                qmin = max(lo / n, CFM * ref["rows"][0][0], floor_lps / n)
                qmax = CFM * ref["rows"][-1][0]
                q = step * math.ceil(qmin / step)
                if q > qmax:
                    rejects.add("catalogue range")
                while q <= qmax:
                    load = terminal(name, q)
                    detail = terminals.plenum(
                        ref["inches"], load["mm"], terminals.BOX_M, name
                    )
                    height = (
                        room["h"]
                        - 0.25
                        - 0.22
                        - (detail["extension_mm"] + detail["projection_mm"]) / 1000
                    )
                    if (
                        height < limits["free_m"]
                        or load["speed"] > limits["maximum_speed"]
                        or load["nc_bound"] > air["terminal_nc"]
                        or load["face_pa"] > air["terminal_pa"]
                    ):
                        rejects.add("neck, NC, pressure or headroom")
                        break
                    fraction = float(np.mean(distances <= load["throw_m"]))
                    ratio = load["throw_m"] / far
                    if screen is not None:
                        comparison["best_coverage"] = max(
                            fraction, comparison["best_coverage"] or 0
                        )
                    if (
                        limits["min_t50_ratio"] <= ratio <= limits["max_t50_ratio"]
                        and fraction >= limits["minimum_coverage"]
                    ):
                        flow = q * n
                        capacity = air["rho"] * air["cp"] * flow / 1000
                        peak = (
                            temp + duty["sensible_w"] * b["loads"]["margin"] / capacity
                        )
                        heat = (
                            air["heat_c"]
                            + duty["heating_w"] * b["loads"]["margin"] / capacity
                        )
                        if abs(peak - air["cool_c"]) <= air["peak_tolerance_k"] + 1e-8:
                            if screen is not None:
                                comparison["qualified"] += 1
                            candidates.append(
                                dict(
                                    key=room["key"],
                                    id=room["id"],
                                    duty=duty,
                                    required_lps=demands,
                                    count=n,
                                    flow_lps=flow,
                                    cooling_peak_c=peak,
                                    heating_supply_c=heat,
                                    supply=outlets,
                                    extract=extracts,
                                    free_m=height,
                                    coverage=fraction,
                                    ratio=ratio,
                                    terminal=load,
                                    **(
                                        dict(
                                            column_gap_m=gap,
                                            covered_points=int(
                                                np.sum(distances <= load["throw_m"])
                                            ),
                                        )
                                        if screen is not None
                                        else {}
                                    ),
                                )
                            )
                        else:
                            rejects.add("peak temperature spread")
                        break
                    rejects.add("throw or coverage")
                    if screen is not None:
                        blocked["throw or coverage"] += 1
                    q += step
    if not candidates:
        raise ValueError(
            room["key"]
            + " at %.1f C / " % temp
            + ", ".join(sorted(rejects))
            + (" / columns " + ",".join(screen.columns) if screen is not None else "")
        )
    best = min(
        candidates,
        key=lambda r: (
            r["flow_lps"],
            r["count"],
            -r["coverage"],
            r["terminal"]["face_pa"],
        ),
    )
    if screen is not None:
        try:
            original = layout(room, air, b, temp, floor_lps=floor_lps)
        except ValueError:
            original = None
        width_mm = (
            25.4 * PANELS[original["terminal"]["model"]]["inches"]["A"]
            if original
            else None
        )
        best["column_check"] = screen.record(original, width_mm, blocked, comparisons)
    return dict(best, viable_layouts=len(candidates), screens=sorted(rejects))
