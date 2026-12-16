"""Square builders' openings for approved direct DX and gravity routes."""

import math

import shapely as sh

from . import bank_space, routed_context, service_passage


def section(line):
    # Minimum coordination width also reserves the family neck.
    return max(48.0, line["od_mm"] + 2 * line["insulation_mm"])


def sleeve(tag, line, room, wall, policy):
    from .room_outdoor import contacts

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


def opening(tag, line, room, wall, policy, axis, core):
    a, b = line["start"], line["end"]
    fall = (a[2] - b[2]) / axis.length
    if fall < 0 or (line["service"] != "C" and fall > 1e-6):
        raise ValueError("Invalid service fall at " + tag)
    z = a[2] - fall * axis.project(core.centroid)
    width = section(line)
    # At a vertical plane the inclined cylinder projects a taller ellipse.
    # Allow the complete centreline drop across the gross wall as well.
    mm = math.ceil(
        width * math.hypot(1, fall)
        + 1000 * fall * core.length
        + 2000 * policy["opening_margin_m"]
        - 1e-7
    )
    projected = dict(
        start=[*a[:2], z], end=[*b[:2], z], mm=mm - 2000 * policy["opening_margin_m"]
    )
    c = routed_context.cut(tag, projected, wall, policy)
    c.update(
        pipe=line["service"],
        envelope_mm=width,
        probe=tag + "@" + wall["id"],
        room=room["key"],
    )
    return c


def clearance(cuts):
    for i, c in enumerate(cuts):
        one = bank_space.cut_outline(c)
        for d in cuts[:i]:
            if ("pipe" in c or "pipe" in d) and (
                abs(c["centre_m"][2] - d["centre_m"][2])
                < (c["opening_m"] + d["opening_m"]) / 2 + 0.02 - 1e-6
                and one.distance(bank_space.cut_outline(d)) < 0.02 - 1e-6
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
                permitted[g[name]["mark"]] = service_passage.path(ref, rooms)
    return permitted


def extents(equipment, pipes):
    for tag, p, z, top in routed_context.bodies(dict(nodes=equipment, ducts={})):
        # A 48 mm square collar on the gravity inlet tilts with the pipe.
        # Include the protruding lip when reserving the exterior bay.
        for line in pipes.values():
            if line["b"] != tag or line["service"] != "C":
                continue
            a, b = line["start"], line["end"]
            u, v = ((i - j) / math.dist(a[:2], b[:2]) for i, j in zip(a[:2], b[:2]))
            lip = 0.024 * abs(a[2] - b[2]) / math.dist(a, b)
            pts = [
                (b[0] + u * lip - t * v, b[1] + v * lip + t * u)
                for t in (-0.024, 0.024)
            ]
            p = sh.union(p, sh.MultiPoint(pts)).convex_hull
        zone = p.buffer(equipment[tag]["access_m"], join_style="mitre")
        yield tag, zone, z, top
    for k, d in pipes.items():
        radius = section(d) / 2000
        a, b = d["start"], d["end"]
        low, high = sorted((a[2], b[2]))
        strip = sh.LineString([a[:2], b[:2]]).buffer(radius, cap_style="flat")
        yield k, strip, low - radius, high + radius


def review(plan, equipment, pipes, scene, policy, allowed, *, air_cuts=(), access=()):
    extra = list(extents(equipment, pipes))
    gap = policy["clearance_m"]
    routed_context.parts(plan, gap, extra=extra, pipes=pipes)
    cuts = []
    for row in extra:
        tag, p, low, high = row
        through = set()
        outside = scene
        if tag in allowed:
            path = allowed[tag]
            through = {r["key"] for r, _ in path}
            if len(path) > 1:
                group = service_passage.review(tag, pipes[tag], path, scene, policy)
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
                routed_context.obstacles(
                    plan,
                    [s for s in scene if s is not hosts[c["guid"]]],
                    [(tag, bank_space.cut_outline(c), z - half, z + half)],
                    policy,
                )
            cuts.extend(group)
            outside = [s for s in scene if all(s is not w for w in hosts.values())]
        routed_context.obstacles(plan, outside, [row], policy)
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
