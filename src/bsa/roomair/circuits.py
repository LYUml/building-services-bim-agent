"""Ceiling allocations and straight runs shared by native and exchange writers."""

import math


def layout(rooms, rows, b):
    nodes = {}
    ducts = {}
    for r, t in zip(rooms, rows, strict=True):
        sx, sy, rx, ry = t["coords"]
        length = math.hypot(sx - rx, sy - ry)
        x = (sx + rx) / 2
        y = (sy + ry) / 2
        z = r["z"] + r["h"] - 0.22
        u = (sx - rx) / length
        v = (sy - ry) / length

        def point(dist):
            return [x + u * dist, y + v * dist, z]

        j = r["key"][1:]
        name = "U" + j
        device = next(q for q in b["devices"] if q[0] == t["indoor"])
        q = round(t["q_lps"] * 3.6, 4)
        args = dict(floor=r["index"], angle=math.atan2(v, u))
        nodes[name] = dict(
            kind="AHU",
            xyz=point(0),
            size=[0.9, max(0.90, device[7] / 1000 + 0.15), 0.44],
            selection=t["indoor"] + " / " + t["outdoor"],
            **args,
        )
        for supply in (True, False):
            sign = 1 if supply else -1
            key = ("S" if supply else "R") + j
            endpoint = sign * length / 2
            nodes[key] = dict(
                kind="terminal",
                xyz=point(endpoint),
                size=[0.52, 0.52, 0.44],
                selection=t.get("terminal", "TMRA") if supply else "Return",
                label=[x - 0.8, y + 0.94, z],
                **args,
            )
            if supply and t.get("terminal", "TMRA") != "TMRA":
                from bsa.split_system.terminal_catalogue import assembly

                node = nodes[key]
                node["diffuser"] = assembly(t["diameter_mm"], node["size"], name=t["terminal"])
            service = "S" if supply else "E"
            ducts["B" + key] = dict(
                a=name if supply else key,
                b=key if supply else name,
                system=service,
                circuit=r["key"] + service,
                mm=t["diameter_mm"],
                q=q,
                start=point(0.45 if supply else endpoint + 0.26),
                end=point(endpoint - 0.26 if supply else -0.45),
            )
    return nodes, ducts
