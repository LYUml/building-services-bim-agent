"""Usable unit footprint and measured passages shared by routing and transfer air.

The geometry search adaptation is documented in docs/REUSE_SURVEY.md.
"""

import itertools
import math

import numpy as np
import shapely as sh
from shapely.geometry import Point, LineString
from shapely.ops import nearest_points

from .spaces import KEEP_OUT


def envelope(elements, rooms, unit):
    footprint = sh.union_all([e["p"] for e in rooms])
    # Close partition gaps. External air space and neighbouring homes are excluded.
    obstacles = [
        e["p"]
        for e in elements
        if e["kind"] in KEEP_OUT or e["category"] == "area" and e["unit"] != unit
    ]
    return footprint.buffer(0.25).buffer(-0.25).difference(sh.union_all(obstacles))


def polygons(g):
    if g.geom_type == "Polygon" and not g.is_empty:
        yield g
    elif hasattr(g, "geoms"):
        for sub in g.geoms:
            yield from polygons(sub)


def adjacency(a, b, allowed, separators):
    ap, bp = a["p"], b["p"]
    if ap.distance(bp) > 0.42:
        return {}
    polys = list(polygons(ap))
    open_passage, proposed = [], []
    for poly in polys:
        for ring in [poly.exterior, *poly.interiors]:
            coords = np.array(ring.coords)
            for x, y in zip(coords, coords[1:]):
                segment = y - x
                L = np.linalg.norm(segment)
                if L < 0.15:
                    continue
                n = math.ceil(L / 0.08)
                samples = x + ((np.arange(n) + 0.5) / n)[:, None] * segment
                line_options = []
                for xy in samples:
                    p = Point(xy)
                    distance = p.distance(bp)
                    if distance > 0.42:
                        line_options.append(None)
                        continue
                    q = nearest_points(p, bp)[1]
                    bridge = LineString([p, q]) if distance > 1e-8 else p
                    test = bridge.buffer(0.011)
                    if not allowed.covers(test):
                        line_options.append(None)
                        continue
                    walls = [e["id"] for e in separators if e["p"].intersects(test)]
                    midpoint = (
                        bridge.interpolate(0.5, normalized=True)
                        if distance > 1.0e-8
                        else p
                    )
                    line_options.append((distance, midpoint.coords[0], walls))

                def add_runs(mask, dest):
                    for valid, group in itertools.groupby(
                        zip(mask, line_options), key=lambda value: value[0]
                    ):
                        nodes = [node for _, node in group]
                        width = len(nodes) * L / n
                        if not valid or width < 0.62:
                            continue
                        distance, xy, walls = nodes[len(nodes) // 2]
                        dest.append(
                            dict(
                                xy=list(xy),
                                span_m=width,
                                gap_m=distance,
                                wall_ids=walls,
                            )
                        )

                add_runs(
                    [v is not None and v[0] < 0.040 and not v[2] for v in line_options],
                    open_passage,
                )
                add_runs([v is not None for v in line_options], proposed)
    candidates = sorted(
        open_passage or proposed, key=lambda c: (-c["span_m"], c["gap_m"])
    )
    if not candidates:
        return {}
    best = candidates[0]
    best["open"] = bool(open_passage)
    return best
