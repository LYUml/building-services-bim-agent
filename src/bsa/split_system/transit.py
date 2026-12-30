"""Straight liquid, gas and gravity runs through one authorized neighbour.

Room uses and depth are project inputs. No implied right to cross a tenant,
fire compartment or structural wall. Never infer an opening from a gap.
"""

import math
import shapely as sh
from shapely.affinity import affine_transform

from bsa.field import spaces
from . import geometry as g
from .sleeve_envelope import HALF

MARGIN = 0.020
EPS = 1e-5
TITLE = "Proposed internal wall openings"


def policy(cfg):
    if "adjacent_service" not in cfg:
        return None
    p = cfg["adjacent_service"]
    if (
        not isinstance(p, dict)
        or set(p) != {"basis", "source", "via_uses", "max_depth_m"}
        or p["basis"] not in ("assumption", "project")
        or not isinstance(p["source"], str)
        or not p["source"].isprintable()
        or not p["source"].strip()
        or not isinstance(p["via_uses"], list)
        or not p["via_uses"]
        or not all(isinstance(k, str) and k.isidentifier() for k in p["via_uses"])
        or len(p["via_uses"]) != len(set(p["via_uses"]))
        or type(p["max_depth_m"]) not in (float, int)
        or not math.isfinite(p["max_depth_m"])
        or p["max_depth_m"] <= 0
    ):
        raise ValueError(
            "Specify adjacent service source, basis, permitted room uses and positive maximum depth in metres"
        )
    if (
        cfg.get("survey_bays_only")
        or cfg.get("all_storeys") is not True
        or cfg.get("whole_window") is not True
        or type(cfg.get("drain_grade")) not in (float, int)
        or not math.isfinite(cfg["drain_grade"])
        or cfg["drain_grade"] < 0.01
    ):
        raise ValueError(
            "Adjacent service requires indoor set-out, all-storey window checks and continuous condensate fall"
        )
    return p


def eligible(room, via, p):
    return (
        via["id"] != room["id"]
        and via["kind"] in p["via_uses"]
        and room["floor"] == via["floor"]
        and abs(room["z"] - via["z"]) < EPS
        and abs(room["h"] - via["h"]) < EPS
    )


def crossing(room, via, slot, survey, b):
    """Measure one uninterrupted wall chord across the full proposed cut and both jambs."""
    p = policy(b["split"])
    if (
        not p
        or not eligible(room, via, p)
        or not survey.context
        or survey.context["pending"]
    ):
        return None
    x, y = slot["anchor"]
    u, v = slot["along"]
    width = HALF + MARGIN
    low = room["z"] + b["limits"]["free_m"]
    top = room["z"] + room["h"] - 0.115
    reach = min(
        p["max_depth_m"],
        max(math.dist((x, y), pt) for pt in sh.get_coordinates(spaces.polygon(via)))
        + 1,
    )
    if reach <= 0.15 or slot["angle"] or abs(math.hypot(u, v) - 1) > 1e-6:
        return None
    run = g.rectangle([x, y], [u, v], -reach, -0.15, width)
    for e in survey.nearby(run, low, top):
        if (
            e["kind"] != "WALL"
            or e["floor"] != room["floor"]
            or e["z"] > low
            or e["z"] + e["h"] < top
            or not e.get("guid")
            or e["guid"] not in survey.context["constant_walls"]
        ):
            continue
        local = affine_transform(e["p"], [-v, u, u, v, x * v - y * u, -x * u - y * v])
        material = local.intersection(sh.box(0.15, -width, reach, width))
        if material.geom_type != "Polygon" or material.is_empty or material.interiors:
            continue
        near, _, far, _ = material.bounds
        if (
            near <= 0.15 + MARGIN
            or far + 0.15 >= reach
            or far - near < EPS
            or not material.buffer(EPS).covers(sh.box(near, -width, far, width))
        ):
            continue
        first = g.rectangle([x, y], [u, v], -near, -0.15, width)
        second = g.rectangle([x, y], [u, v], -far - 0.15, -far, width)
        if not spaces.polygon(via).buffer(EPS).covers(first) or not spaces.polygon(
            room
        ).buffer(EPS).covers(second):
            continue
        corridor = g.rectangle([x, y], [u, v], -far - 0.15, -0.15, width)
        found = survey.nearby(corridor, low, top)
        expected = {room["id"], via["id"], e["id"]}
        if len(found) != 3 or {f["id"] for f in found} != expected:
            continue
        return dict(
            via=via["key"],
            via_id=via["id"],
            use=via["kind"],
            host=e["id"],
            guid=e["guid"],
            near_m=near,
            far_m=far,
            basis=p["basis"],
            source=p["source"],
        )
    return None


def slots(room, rooms, scene, survey, b, piers):
    p = policy(b["split"])
    if not survey or not survey.context or survey.context["pending"]:
        raise ValueError("Adjacent service requires complete IFC obstacle geometry")
    for other in rooms:
        if not eligible(room, other, p):
            continue
        if other["id"] not in piers:
            piers[other["id"]] = survey.axes(
                other, [s for s in g.piers(other, scene, b) if s["angle"] == 0]
            )[0]
        for slot in piers[other["id"]]:
            if record := crossing(room, other, slot, survey, b):
                yield dict(slot, transit=record)


def envelope(slot, job, depth, span, width, tolerance):
    """Reserve the full service axis and the indoor access allowance at all offsets."""
    return sh.union_all(
        list(reservations(slot, job, depth, span, width, tolerance).values())
    )


def reservations(slot, job, depth, span, width, tolerance):
    """Retain the individual reservations when locating a blocked move."""
    a, d = slot["anchor"], slot["along"]
    return dict(
        outdoor=sh.Polygon(job["reservation"]),
        services=g.rectangle(a, d, -depth - tolerance, slot["setback_m"], 0.22),
        indoor=g.rectangle(
            a,
            d,
            -depth - width / 2 - tolerance,
            -depth + width / 2 + tolerance,
            span / 2 + 0.51,
        ),
    )


def opening(slot, low, high, key):
    t = slot["transit"]
    front, back = t["near_m"], t["far_m"]
    a, d = slot["anchor"], slot["along"]
    return dict(
        probe=key,
        centre_m=g.at(a, d, -(front + back) / 2) + [(low + high) / 2],
        along=d,
        opening_m=2 * HALF,
        height_m=high - low,
        depth_m=back - front,
    )


def register(level, cuts, slot, low, high, key):
    t = slot["transit"]
    profile = g.rectangle(
        slot["anchor"], slot["along"], -t["far_m"] - MARGIN, -t["near_m"] + MARGIN, HALF
    )
    cuts.append((low, high, profile))
    level.setdefault("service_openings", []).append(opening(slot, low, high, key))


def verify(room, rooms, slot, survey, b, n, measured):
    key = room["key"]
    t = slot["transit"]
    via = [r for r in rooms if r["key"] == t["via"]]
    if len(via) != 1 or crossing(room, via[0], slot, survey, b) != t:
        raise ValueError("Unverified internal partition " + key)
    j = key[1:]
    cfg = b["split"]
    low = (
        n["C" + j]["end"][2]
        - 0.06
        - cfg.get("setout_tolerance_m", 0) * cfg["drain_grade"]
    )
    high = n["L" + j]["end"][2] + 0.06
    cut = opening(slot, low, high, key)
    wall = cut["depth_m"]
    expected = [
        cut["opening_m"],
        cut["height_m"],
        0,
        wall,
        wall,
        wall,
        wall,
        0,
        0,
        0,
        0,
    ]
    if len(measured) != len(expected) or not all(
        math.isclose(observed, target, rel_tol=0, abs_tol=0.0002)
        for observed, target in zip(measured, expected, strict=True)
    ):
        raise ValueError("Reopened partition opening " + key)
    # Intersect all three installed segments with both faces. A clear hole
    # elsewhere in the same wall cannot satisfy a crossing.
    a = slot["anchor"]
    u, v = slot["along"]
    for kind in "CLG":
        item = n[kind + j]
        start, end = item["start"], item["end"]
        d0, d1 = [(p[0] - a[0]) * -v + (p[1] - a[1]) * u for p in (start, end)]
        r = item["od_mm"] / 2000
        if not d0 > t["far_m"] > t["near_m"] > d1:
            raise ValueError("Missing partition crossing " + kind + j)
        for d in (t["near_m"], t["far_m"]):
            f = (d0 - d) / (d0 - d1)
            x, y, z = [s + (e - s) * f for s, e in zip(start, end, strict=True)]
            if (
                abs((x - a[0]) * u + (y - a[1]) * v) + r >= HALF
                or not low + r < z < high - r
            ):
                raise ValueError("Pipe outside partition opening " + kind + j)
    return dict(
        t,
        centre_m=cut["centre_m"],
        band_m=[low, high],
        width_m=measured[0],
        height_m=measured[1],
        wall_m=measured[3],
        approved=False,
    )


def note(key, data):
    if t := data.get("partition"):
        return (
            f"{key} via {t['via']} / Wall {t['wall_m'] * 1000:.0f} mm / "
            f"Cut {t['width_m'] * 1000:.0f} x {t['height_m'] * 1000:.0f} mm / Fire and structure review"
        )


def rows(rooms):
    for key, data in sorted(rooms.items()):
        if t := data.get("partition"):
            yield [
                key,
                t["via"],
                t["host"],
                *[f"{x:+.3f}" for x in t["centre_m"]],
                *[f"{t[k] * 1000:.1f}" for k in ("width_m", "height_m", "wall_m")],
                t["basis"],
            ]
