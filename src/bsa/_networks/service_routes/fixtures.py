"""Check explicit axis-aligned lighting reserves against the actual routing band."""

from itertools import combinations

from shapely import Polygon, box

from .geometry import _boxes
from .grid import TOL


def _shape(p):
    return Polygon([v[:2] for v in p["loops_m"][0]], [[v[:2] for v in r] for r in p["loops_m"][1:]])


def _conflict(a, b, distance):
    if max(a["lo"] - b["hi"], b["lo"] - a["hi"]) >= distance - TOL:
        return False
    if distance > TOL:
        return a["rect"].distance(b["rect"]) < distance - TOL
    return a["rect"].intersection(b["rect"]).area > TOL**2


def design(site, annual, scenes, settings):
    """A light's declared optical centre is at the middle of its reserved box."""
    mapping = site["to_model"]
    if mapping["origin_m"] != [0, 0, 0] or mapping["x_axis"] != [1, 0, 0]:
        raise ValueError("The fixture check requires an aligned IFC routing site")
    gap = settings["clearance_m"]
    w, d, h = settings["size_m"]
    spaces = {r["id"]: r for r in annual["project"]["building"]["spaces"]}
    obstacles = []
    for ob in site["obstacles"]:
        z = ob["loops_m"][0][0][2]
        obstacles.append(dict(id=ob["id"], lo=z, hi=z + ob["height_m"], rect=_shape(ob)))
    fixtures, failures = [], []
    for scene in scenes:
        room = spaces[scene["name"]]
        x, y, z = room["origin_m"]
        a, b, c = room["size_m"]
        limits = box(x, y, x + a, y + b).buffer(-gap + TOL, join_style="mitre")
        for light in scene["luminaires"]:
            u, v, level = (p + q for p, q in zip(room["origin_m"], light["position_m"], strict=True))
            rect = box(u - w / 2, v - d / 2, u + w / 2, v + d / 2)
            item = dict(id=scene["name"] + "-" + light["id"], centre_m=[u, v, level],
                        rect=rect, lo=level - h / 2, hi=level + h / 2)
            if not limits.covers(rect) or min(item["lo"] - z, z + c - item["hi"]) < gap - TOL:
                failures.append(item["id"] + " outside room clearance")
            for other in obstacles:
                if _conflict(item, other, gap):
                    failures.append(item["id"] + " conflicts with " + other["id"])
            fixtures.append(item)
    for first, second in combinations(fixtures, 2):
        if _conflict(first, second, gap):
            failures.append(first["id"] + " conflicts with " + second["id"])
    return fixtures, failures


def conflicts(grid, tree, fixtures, gap):
    """Conservative maximum outer sections are common to all pricing schedules."""
    messages = []
    for bounds, nodes, straight in _boxes(grid, tree):
        (x0, x1), (y0, y1) = bounds
        lo, hi = grid.site["z_m"] - grid.diameter / 2, grid.site["z_m"] + grid.diameter / 2
        if not straight:
            port = tree["nodes"][next(iter(nodes))].get("connection")
            if port:
                lo, hi = port["box_min_m"][2], port["box_max_m"][2]
        part = dict(rect=box(x0, y0, x1, y1), lo=lo, hi=hi)
        for fixture in fixtures:
            if _conflict(part, fixture, gap):
                messages.append(fixture["id"] + " conflicts with service at " + "/".join(sorted(nodes)))
    return messages
