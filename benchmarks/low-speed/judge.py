"""Solve the L tap independently from the supplied network tables. No BSA imports."""

from pathlib import Path
from statistics import mean
import math
import runpy
import shapely as sh

HERE = Path(__file__).resolve().parent
previous = runpy.run_path(str(HERE.parent / "operating/judge.py"))
lookup = runpy.run_path(str(HERE.parent / "split-system/judge.py"))["line"]


def operating(item, choice, b):
    code = item["indoor"]
    device = b["products"]["devices"][code]
    data = b["low_fan"]["samples"][device["fan"]]
    rows = (
        b["tms20"]["rows"]
        if item["terminal"] == "TMS20"
        else b["products"]["tmra"][str(item["mm"])]
    )
    term = [[t[0] * 0.4719474432, *t[1:]] for t in rows]
    q = item["lps"]
    d = item["mm"] / 1000
    limits = b["limits"]
    vel = 4 * q / (1000 * math.pi * d * d)
    k = limits["k"] + limits["friction_factor"] * (choice["span_m"] - 1.42) / d
    fixed = limits["return_pa"] + item["trim_pa"] + b["loads"]["rho"] * vel**2 / 2 * k

    def point(add):
        def residual(x):
            return (
                lookup(data, x, 1)
                - (fixed + add) * (x / q) ** 2
                - 249.08891 * lookup(term, x, 4)
            )

        a = max(data[0][0], term[0][0])
        c = min(data[-1][0], term[-1][0])
        if a >= c or residual(a) < 0 or residual(c) > 0:
            raise ValueError("Unsupported low fan intersection")
        for _ in range(54):
            mid = (a + c) / 2
            if residual(mid) > 0:
                a = mid
            else:
                c = mid
        if abs(residual(c)) > 1e-7:
            raise ValueError("Pressure mismatch")
        return dict(lps=c, fan_pa=lookup(data, c, 1), t50_m=0.3048 * lookup(term, c, 3))

    return dict(clean=point(0), loaded=point(b["split"]["filter_allowance_pa"]))


def verify_bay(model, z, slot, out, cfg):
    """Recover the station, yaw and clearances without using the survey generator."""
    rot = slot["angle"]
    if abs(rot) > 30 or rot % cfg["axis_step_deg"]:
        raise ValueError("Invalid service angle")
    x, y = slot["anchor"]
    u, v = slot["along"]
    anchor = complex(x, y)
    axis = complex(u, v)
    target = axis * complex(math.cos(math.radians(rot)), -math.sin(math.radians(rot)))

    def on_grid(edge):
        if not edge["out"]:
            return False
        a = complex(*edge["a"])
        line = complex(*edge["b"]) - a
        if abs(line) < 0.85 or abs(line / abs(line) - target) > 1e-7:
            return False
        t = (anchor - a) / target
        station = (t.real - 0.42) * 1000 / cfg["station_pitch_mm"]
        return (
            abs(t.imag) < 1e-7
            and abs(round(station) - station) < 1e-7
            and -0.000001 <= station
            and t.real <= abs(line) - 0.41 + 1e-7
        )

    if abs(abs(axis) - 1) > 1e-7 or not any(on_grid(e) for e in z["edges"]):
        raise ValueError("Station not on exterior grid")

    def corridor(a, c, half):
        return sh.LineString([(x + v * d, y - u * d) for d in (a, c)]).buffer(
            half, cap_style="flat"
        )

    route = corridor(-0.05, out, 0.22)
    reserve = corridor(
        cfg["back_from_inner_face_m"] - 0.20,
        out + 0.373 + cfg["discharge_m"],
        0.435 + cfg["access_side_m"],
    )
    receptor = corridor(cfg["air_break_m"], cfg["air_break_m"] + 0.15, 0.21)
    for e in model["elements"]:
        if e["floor"] != z["floor"]:
            continue
        shape = sh.from_wkt(e["wkt"])
        if e["kind"] in (
            "WINDOW",
            "COLUMN",
            "DOOR",
            "ENTRANCE_DOOR",
        ) and shape.intersects(route):
            raise ValueError("Service strip obstructed")
        if (
            e["category"] in ("area", "separator", "opening")
            and e["kind"] not in ("VOID", "OUTDOOR_VOID")
            and (shape.intersects(reserve) or shape.intersects(receptor))
        ):
            raise ValueError("Outdoor space obstructed")


def review(m, b, p, hashes):
    if not b["split"]["low_fan_network"]:
        raise ValueError("Expected L network")
    grade = previous["review"](m, b, p, hashes)
    if "details" not in grade:
        return grade
    grade["rated_quality"] = grade["quality"]
    choices = {t["key"]: t for t in p["choices"]}
    for z in m["zones"]:
        key = z["key"]
        v = grade["details"][key]
        choice = choices[key]
        if "station_pitch_mm" in b["split"]:
            spec = b["split"]
            verify_bay(
                m,
                z,
                m["mounts"][key][choice["mount"]],
                choice.get("setback_m", spec["back_from_inner_face_m"]),
                spec,
            )
        points = operating(v, choice, b)

        def coverage(q):
            spec = dict(b, cooling_speeds_lps={v["indoor"]: [q]})
            return previous["reduced"](z, v, choice, m["mounts"][key], spec)

        for point in points.values():
            point["trials"] = coverage(point["lps"])
        v["low_fan"] = points
        v["rated_low"] = v["worst_low"]
        v["low_trials"] = [
            min(t)
            for t in zip(
                v["low_trials"],
                points["clean"]["trials"],
                points["loaded"]["trials"],
                strict=True,
            )
        ]
        v["worst_low"] = min(v["low_trials"])
        v["score"] += 15 * (v["worst_low"] - v["rated_low"])
        grade["checks"] += 8
    grade["quality"] = mean(t["score"] for t in grade["details"].values()) + min(
        20, max(0, b["split"]["window_dba"] - grade["worst_dba"])
    )
    return grade
