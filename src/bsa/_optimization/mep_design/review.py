"""Direct clearance checks on native measurements for a selected combination."""

from itertools import combinations
from math import dist, hypot
from shapely import box, Polygon

from .spatial import Box, detail


def _obstacles(site, elements, margin):
    nearest = None
    checks = 0
    for o in site["obstacles"]:
        rings = [[p[:2] for p in loop] for loop in o["loops_m"]]
        shape = Polygon(rings[0], rings[1:])
        low = o["loops_m"][0][0][2]
        high = low + o["height_m"]
        for item in elements:
            rect = box(*item.lo[:2], *item.hi[:2])
            vertical = max(low - item.hi[2], item.lo[2] - high)
            gap = hypot(rect.distance(shape), max(0, vertical))
            checks += 1
            if ((vertical < -1e-7 and rect.intersection(shape).area > 1e-12) or gap < margin - 1e-7):
                raise ValueError(f'{item.mark} does not clear measured obstacle {o["id"]}')
            if nearest is None or gap < nearest["gap_m"]:
                nearest = dict(gap_m=gap, mark=item.mark, obstacle=o["id"])
    return dict(checks=checks, closest=nearest, clearance_m=margin)


def clearances(groups, reservations, gap, light_gap):
    saved = {}
    for name, layout in groups.items():
        saved[name] = []
        for expected in layout.boxes:
            item = reservations[expected.mark]
            actual = Box(expected.mark, tuple(item["lo"]), tuple(item["hi"]))
            if max(dist(actual.lo, expected.lo), dist(actual.hi, expected.hi)) > 1e-7:
                raise ValueError("IFC placement changed service reserve " + expected.mark)
            saved[name].append(actual)
    if len(reservations) != sum(map(len, saved.values())):
        raise ValueError("Envelope inventory changed")
    pairs, obstacles = {}, {}
    for a, b in combinations(saved, 2):
        pairs[a + "_" + b] = detail(saved[a], saved[b], gap)
    for name, layout in groups.items():
        items = saved[name]
        if layout.fixtures:
            ids = {"L-" + row["id"] for row in layout.fixtures}
            lights = [x for x in items if x.mark in ids]
            items = [x for x in items if x.mark not in ids]
            pairs["air_lights"] = detail(items, lights, light_gap)
            obstacles["lights"] = _obstacles(layout.grid.site, lights, light_gap)
        obstacles[name] = _obstacles(layout.grid.site, items, layout.grid.gap)
    if any(row["failures"] for row in pairs.values()):
        raise ValueError("Reopened native geometries violate the requested service clearances")
    return dict(pairs=pairs, obstacles=obstacles,
                cross_service_minimum_m=min(v["minimum_gap_m"] for k, v in pairs.items() if k != "air_lights"),
                measured_reserves=len(reservations))
