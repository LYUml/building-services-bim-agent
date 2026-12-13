"""Prepare neutral architectural candidates before HVAC design."""

import math
import numpy as np
import shapely as sh
from bsa.field import spaces
from bsa.roomair import survey
from . import geometry as g, sound


def stations(room, scene, b):
    """Check a strip for a small indoor unit. Final check uses the chosen unit dimensions."""
    poly = spaces.polygon(room).difference(scene["inside"])
    clear = poly.buffer(-0.515, quad_segs=16)
    if clear.is_empty:
        return []
    sh.prepare(clear)
    rows = []
    depths = np.arange(
        1.10,
        min(7.41, math.hypot(*np.subtract(poly.bounds[2:], poly.bounds[:2]))),
        0.10,
    )
    for bay in g.piers(room, scene, b):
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
    by = spaces.parse(m)
    mounts = {}
    glazing = {}
    for level in levels:
        els = by[level["id"]]
        scene = g.geo(els)
        glazing[level["id"]] = sound.receivers(els)
        for room in level["rooms"]:
            mounts[room["key"]] = stations(room, scene, b)
    return dict(m, zones=survey.flatten(levels), mounts=mounts, receivers=glazing)
