"""Air-service solids and gap checks in plan coordinates and metres above datum.

Spacing compares installed parts with a tolerance for adjacent network items.
A proposal checks its reserved envelopes against all items except its owner.
"""

from itertools import combinations

import shapely as sh


def solids(net):
    for key, n in net["nodes"].items():
        x, y, z = n["xyz"]
        dx, dy, h = n["size"]
        bottom = z - h / 2
        if "diffuser" in n:
            panel = n["diffuser"]
            dx = dy = max(dx, panel["module_mm"] / 1000)
            bottom -= (panel["extension_mm"] + panel["projection_mm"]) / 1000
        yield (
            key,
            sh.box(x - dx / 2, y - dy / 2, x + dx / 2, y + dy / 2),
            bottom,
            z + h / 2,
        )
    for key, d in net["ducts"].items():
        line = sh.LineString([d["start"][:2], d["end"][:2]])
        radius = d["mm"] / 2000
        z = d["start"][2]
        yield key, line.buffer(radius, cap_style="flat"), z - radius, z + radius


def check_spacing(banks, air):
    parts = {}
    ducts = {}
    for entry in banks:
        net = entry["network"]
        for k, p, a, c in solids(net):
            if k in parts:
                raise ValueError("Duplicate air service mark " + k)
            parts[k] = (p, a, c)
        ducts.update(net["ducts"])
    for key, other in combinations(parts, 2):
        if any(
            a in ducts and b in (ducts[a]["a"], ducts[a]["b"])
            for a, b in ((key, other), (other, key))
        ):
            continue
        p, z, top = parts[key]
        q, low, high = parts[other]
        if (
            min(top, high) - max(z, low) > -air["clearance_m"] + 1e-7
            and p.distance(q) < air["clearance_m"] - 1e-7
        ):
            raise ValueError("Air service clash " + key + " with " + other)


def blocked(parts, others, margin, owner):
    for poly, low, high in parts:
        for key, ob, lo, hi in others:
            if (
                key != owner
                and min(high, hi) > max(low, lo) - margin
                and poly.distance(ob) < margin
            ):
                return key
    return None
