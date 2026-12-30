"""Square builders' openings for approved direct DX and gravity routes."""

import shapely as sh

from . import passage_geometry, route_geometry
from .sleeve_geometry import extents as extents, opening as opening, section as section
from .wall_geometry import contacts, cut_outline


def sleeve(tag, line, room, wall, policy):
    if not any(w["id"] == wall["id"] for w, _, _, _ in contacts(room, [wall])):
        raise ValueError("Unconfirmed exterior wall for " + tag)
    a, b = line["start"], line["end"]
    axis = sh.LineString([a[:2], b[:2]])
    core = axis.intersection(wall["p"])
    if (
        not isinstance(core, sh.LineString)
        or core.length <= 1e-5
        or not room["p"].covers(sh.Point(a[:2]))
    ):
        raise ValueError("Expected a through pipe run from " + room["key"])
    c = opening(tag, line, room, wall, policy, axis, core)
    width = c["envelope_mm"]
    gap = policy["clearance_m"]
    radius = width / 2000
    # Allow no other wall, return or unaccounted space along the room segment.
    near = sh.LineString([a[:2], core.coords[0]])
    far = sh.LineString([core.coords[-1], b[:2]])
    if not (
        room["p"].buffer(1e-5).covers(near.buffer(radius + gap, cap_style="flat"))
        and room["p"].disjoint(far.buffer(radius, cap_style="flat"))
        and min(a[2], b[2]) - radius >= room["z"] + policy["free_m"] - 1e-6
        and max(a[2], b[2]) + radius + gap <= room["z"] + room["h"] + 1e-6
    ):
        raise ValueError("Check interior pipe clearance or headroom at " + tag)
    return c


def clearance(cuts):
    for i, c in enumerate(cuts):
        one = cut_outline(c)
        for d in cuts[:i]:
            if ("pipe" in c or "pipe" in d) and (
                abs(c["centre_m"][2] - d["centre_m"][2])
                < (c["opening_m"] + d["opening_m"]) / 2 + 0.02 - 1e-6
                and one.distance(cut_outline(d)) < 0.02 - 1e-6
            ):
                raise ValueError(
                    "Check return between openings " + c["probe"] + " / " + d["probe"]
                )


def permissions(groups, rooms):
    permitted = {}
    for tag, entries in groups.items():
        for kind, g in entries.items():
            if "passage" not in g:
                continue
            ref = g["passage"]
            if ref["room"] not in rooms:
                raise ValueError("Missing passage room at " + tag)
            for name in ("C",) if kind == "drain" else ("L", "G"):
                permitted[g[name]["mark"]] = passage_geometry.path(ref, rooms)
    return permitted


def review(plan, equipment, pipes, scene, policy, allowed, *, air_cuts=(), access=()):
    extra = list(extents(equipment, pipes))
    gap = policy["clearance_m"]
    route_geometry.parts(plan, gap, extra=extra, pipes=pipes)
    cuts = []
    for row in extra:
        tag, p, low, high = row
        through = set()
        outside = scene
        if tag in allowed:
            path = allowed[tag]
            through = {r["key"] for r, _ in path}
            if len(path) > 1:
                group = passage_geometry.review(tag, pipes[tag], path, scene, policy)
            else:
                ((room, guid),) = path
                hosts = [
                    w
                    for w in scene
                    if w.get("guid") == guid
                    and w["kind"] == "WALL"
                    and w["floor"] == room["floor"]
                ]
                if len(hosts) != 1:
                    raise ValueError("Missing or repeated service wall at " + tag)
                group = [sleeve(tag, pipes[tag], room, hosts[0], policy)]
            hosts = {
                w["guid"]: w
                for w in scene
                if w.get("kind") == "WALL"
                and w["floor"] == path[0][0]["floor"]
                and w.get("guid") in {c["guid"] for c in group}
            }
            for c in group:
                half = c["opening_m"] / 2
                z = c["centre_m"][2]
                route_geometry.obstacles(
                    plan,
                    [s for s in scene if s is not hosts[c["guid"]]],
                    [(tag, cut_outline(c), z - half, z + half)],
                    policy,
                )
            cuts.extend(group)
            outside = [s for s in scene if all(s is not w for w in hosts.values())]
        route_geometry.obstacles(plan, outside, [row], policy)
        for area in scene:
            if area["category"] != "area" or area.get("id") in through:
                continue
            if min(high, area["z"] + area["h"]) > max(low, area["z"]) and area[
                "p"
            ].intersects(p):
                raise ValueError(
                    "Check proposed external service " + tag + " against " + area["id"]
                )
        for name, bay, z, top in access:
            if (
                min(high, top) - max(low, z) > -gap + 1e-7
                and p.distance(bay) < gap - 1e-7
            ):
                raise ValueError("Pipe at access " + name + " / " + tag)
    clearance([*air_cuts, *cuts])
    return cuts
