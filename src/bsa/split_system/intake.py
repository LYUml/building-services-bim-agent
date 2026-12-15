"""Prepare neutral architectural candidates before HVAC design."""

import math
import numpy as np
import shapely as sh
from bsa.field import spaces
from bsa.roomair import survey
from . import facade, geometry as g, sound, transit


def stations(room, scene, b, *, slots=None):
    """Check a strip for a small indoor unit. Final check uses the chosen unit dimensions."""
    poly = spaces.polygon(room).difference(scene["inside"])
    clear = poly.buffer(-0.515, quad_segs=16)
    if clear.is_empty:
        return []
    sh.prepare(clear)
    rows = []
    diameter = math.hypot(*np.subtract(poly.bounds[2:], poly.bounds[:2]))
    for bay in g.piers(room, scene, b) if slots is None else slots:
        maximum = min(7.41, diameter)
        if entry := bay.get("transit"):
            maximum = min(
                b["split"]["adjacent_service"]["max_depth_m"] + 1e-9,
                entry["far_m"] + diameter,
            )
        depths = np.arange(1.10, maximum, 0.10)
        x, y = bay["anchor"]
        u, v = bay["along"]
        # Whole straight path must fit even in rooms with a recess.
        px, py = x - v * depths, y + u * depths
        ok = sh.contains_xy(clear, px, py)
        bounds = []
        for span in (1.72, 1.98, 2.24):
            hit = (
                ok
                & sh.contains_xy(clear, px + span * u / 2, py + span * v / 2)
                & sh.contains_xy(clear, px - span * u / 2, py - span * v / 2)
            )
            if not hit.any():
                continue
            depths_ok = depths[hit]
            if not poly.equals(poly.convex_hull):
                ends = np.stack([px[hit], py[hit]], axis=1)
                wires = sh.linestrings(
                    np.stack(
                        [
                            ends + [u * span / 2, v * span / 2],
                            ends - [u * span / 2, v * span / 2],
                        ],
                        axis=1,
                    )
                )
                depths_ok = depths_ok[sh.covers(clear, wires)]
            if len(depths_ok):
                left = round(float(depths_ok[0]), 2)
                right = round(float(depths_ok[-1]), 2)
                for d in (right, left):
                    try:
                        g.check_geometry(
                            room, scene, bay, g.points(bay, d, span, 1), 0.90, d
                        )
                    except ValueError:
                        break
                else:
                    bounds.append([span, left, right])
        if bounds:
            rows.append(dict(bay, depths=bounds))
    return rows


def intake(m, b):
    levels = survey.prepare(m, b)
    cfg = b["split"]
    combined = cfg.get("all_storeys") and len(levels) > 1
    distances = cfg.get("platforms_m", [])
    if "platforms_m" in cfg and (
        not distances
        or sorted(set(distances)) != distances
        or distances[0] != cfg["back_from_inner_face_m"]
        or not all(0.90 <= x <= 2.0 for x in distances)
    ):
        raise ValueError("Survey supported rack setbacks in ascending metres")
    if not 0 <= cfg.get("setout_tolerance_m", 0) <= 0.10:
        raise ValueError("Check installation tolerance")
    by = spaces.parse(m)
    crossing = transit.policy(cfg)
    survey_3d = (
        facade.Survey(by, m["facade_context"])
        if m.get("facade_context", {}).get("bodies")
        or crossing
        and m.get("facade_context")
        else None
    )
    if crossing and (not survey_3d or survey_3d.context["pending"]):
        raise ValueError("Adjacent service requires complete IFC obstacle geometry")
    conflicts = {}
    mounts = {}
    glazing = {}
    for level in levels:
        piers = {}
        els = by[level["id"]]
        scene = g.geo(els, m.get("facade_context"))
        if not combined or not glazing:
            glazing["combined" if combined else level["id"]] = sound.survey_windows(
                by, level["id"], cfg
            )
        for room in level["rooms"]:
            if cfg.get("survey_bays_only"):
                spans = cfg["spans_m"]
                if not spans or any(not 1.72 <= v <= 2.32 for v in spans):
                    raise ValueError("Check admissible air terminal separation")
                # Architecture-only survey. No indoor terminal or preferred depth in the input.
                mounts[room["key"]] = [
                    dict(slot, depths=[[v, 1.10, 7.40] for v in spans])
                    for slot in g.piers(room, scene, b)
                ]
            else:
                mounts[room["key"]] = stations(room, scene, b)
            if survey_3d is not None:
                name = room["key"]
                mounts[name], check = survey_3d.axes(room, mounts[name])
                if check["blockers"]:
                    conflicts[name] = check
            if crossing and not mounts[room["key"]]:
                options = transit.slots(
                    room, level["rooms"], scene, survey_3d, b, piers
                )
                mounts[room["key"]] = stations(room, scene, b, slots=options)
    result = dict(m, zones=survey.flatten(levels), mounts=mounts, receivers=glazing)
    if conflicts:
        result["facade_conflicts"] = conflicts
    else:
        result.pop("facade_conflicts", None)
    return result
