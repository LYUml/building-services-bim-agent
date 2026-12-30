"""Envelope, fall and clearance geometry for insulated and gravity runs."""

import math

import shapely as sh

from .route_geometry import bodies
from .wall_geometry import cut


def section(line):
    # Minimum coordination width also reserves the family neck.
    return max(48.0, line["od_mm"] + 2 * line["insulation_mm"])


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
        width * math.hypot(1, fall) + 1000 * fall * core.length + 2000 * policy["opening_margin_m"] - 1e-7
    )
    projected = dict(start=[*a[:2], z], end=[*b[:2], z], mm=mm - 2000 * policy["opening_margin_m"])
    c = cut(tag, projected, wall, policy)
    c.update(
        pipe=line["service"],
        envelope_mm=width,
        probe=tag + "@" + wall["id"],
        room=room["key"],
    )
    return c


def extents(equipment, pipes):
    for tag, p, z, top in bodies(dict(nodes=equipment, ducts={})):
        # A 48 mm square collar on the gravity inlet tilts with the pipe.
        # Include the protruding lip when reserving the exterior bay.
        for line in pipes.values():
            if line["b"] != tag or line["service"] != "C":
                continue
            a, b = line["start"], line["end"]
            u, v = ((i - j) / math.dist(a[:2], b[:2]) for i, j in zip(a[:2], b[:2]))
            lip = 0.024 * abs(a[2] - b[2]) / math.dist(a, b)
            pts = [(b[0] + u * lip - t * v, b[1] + v * lip + t * u) for t in (-0.024, 0.024)]
            p = sh.union(p, sh.MultiPoint(pts)).convex_hull
        zone = p.buffer(equipment[tag]["access_m"], join_style="mitre")
        yield tag, zone, z, top
    for k, d in pipes.items():
        radius = section(d) / 2000
        a, b = d["start"], d["end"]
        low, high = sorted((a[2], b[2]))
        strip = sh.LineString([a[:2], b[:2]]).buffer(radius, cap_style="flat")
        yield k, strip, low - radius, high + radius
