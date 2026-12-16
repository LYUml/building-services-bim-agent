"""Room-centred supply and return trees from surveyed footprints in metres."""

import math

import shapely as sh
from shapely import affinity

from bsa.field import spaces
from .route_options import RouteOptions


def cells(p, points):
    """Split the surveyed room at the nearest-outlet bisectors."""
    if len(points) == 1:
        return [p]
    if len(set(map(tuple, points))) != len(points):
        raise ValueError("Repeated supply locations")
    diagram = sh.voronoi_polygons(
        sh.MultiPoint(points), extend_to=p.envelope, ordered=True
    )
    return [cell.intersection(p) for cell in diagram.geoms]


def reach(p, points):
    """Maximum in-plan distance to the nearest centre over the actual polygon."""
    return max(
        math.dist(point, q)
        for point, cell in zip(points, cells(p, points), strict=True)
        for q in sh.get_coordinates(cell)
    )


def trees(stations, bands, height, duty):
    """Combine the accessible lateral paths. Retain all real splits and turns."""
    root = (0.0, 0.0)
    goals = {(x, height): duty for x in stations}
    paths = {k: [] for k in goals}
    for tip in paths:
        x = tip[0]
        if x == 0:
            paths[tip].append([root, *[(0.0, b) for b in bands], tip])
        else:
            for y in bands:
                path = [root]
                path.extend((0.0, b) for b in bands if b <= y)
                path.extend(
                    (i, y)
                    for i in sorted(stations, key=abs)
                    if i * x > 0 and abs(i) <= abs(x)
                )
                path.extend((x, b) for b in bands if b > y)
                # The last tee arm can terminate directly at a neck.
                paths[tip].append(path if path[-1] == tip else [*path, tip])
    unique = set()
    for flows in RouteOptions(root, paths, goals).create_graph_options():
        edges = collapse(flows, root)
        signature = tuple(sorted(edges))
        if signature not in unique:
            unique.add(signature)
            yield edges


def collapse(flows, root):
    """Omit free collinear waypoints, never a tee or an elbow."""
    edges = dict(flows)
    for p in sorted({a for a, b in edges} - {root}):
        outgoing = [b for a, b in edges if a == p]
        if len(outgoing) != 1:
            continue
        c = outgoing[0]
        (a,) = [k for k, v in edges if v == p]
        if a[0] == p[0] == c[0] or a[1] == p[1] == c[1]:
            edges[a, c] = edges.pop((a, p))
            del edges[p, c]
    return edges


def centred_branches(xs, spacing):
    """Align one inner station with a fixed cabinet while retaining every outlet.

    Odd counts already include a station at the origin. In even rows either
    inner station can replace a turn with a takeoff on the centre trunk.
    """
    if len(xs) % 2:
        return
    for i in (len(xs) // 2 - 1, len(xs) // 2):
        shifted = list(xs)
        shifted[i] = 0.0
        if min(b - a for a, b in zip(shifted, shifted[1:])) >= spacing - 1e-7:
            yield shifted


def placements(p, n, unit, spec, *, end_feed=False):
    """Search both long and short axes, multiple spacings and trunk locations."""
    _, _, u, v = spaces.frame(p)
    theta = math.atan2(v, u) % math.pi
    gap = spec["clearance"]["clearance_m"]
    neck = spec["terminal"]["size"]
    joint = spec["joint"]["size"]
    for angle in (theta, theta - math.pi / 2):
        shape = affinity.rotate(p, -angle, origin=(0, 0), use_radians=True)
        x, y, r, t = shape.bounds
        if r - x < neck[0] * n + gap * (n + 1):
            continue
        # Do not assume that either the centroid or the box centre is inside.
        mid = ((x + r) / 2, (y + t) / 2)
        centres = [mid]
        if abs(shape.area - (r - x) * (t - y)) > 0.001:
            centres.extend([shape.centroid.coords[0], spaces.seed(shape).coords[0]])
        for cx, cy in dict.fromkeys(centres):
            span = 2 * min(cx - x, r - cx)
            limit = min(cy - y, t - cy) - neck[1] / 2 - gap - 0.002
            spool = max(spec["min_run_m"], gap)
            start = unit["size"][1] / 2 + neck[1] / 2 + spool
            if n > 1:
                start += joint[1] + spool
            start = max(start, spec["min_separation_m"] / 2)
            if start > limit:
                continue
            for offset in sorted({start, (start + limit) / 2, limit}):
                bands = []
                if n > 1:
                    lo = (unit["size"][1] + joint[1]) / 2 + spool
                    hi = offset - (neck[1] + joint[1]) / 2 - spool
                    bands = [
                        lo + (hi - lo) * q
                        for q in ((0.5,) if hi - lo < 0.06 else (0.0, 0.5, 1.0))
                    ]
                for factor in (1.0,) if n == 1 else (1.0, 0.8):
                    xs = [(2 * i + 1 - n) * factor * span / (2 * n) for i in range(n)]
                    if n > 1 and xs[1] - xs[0] < neck[0] + gap:
                        continue
                    ca, sa = math.cos(angle), math.sin(angle)
                    if "supply_outlets" in spec:
                        pitch = max(neck[0] + gap, joint[0] + spool)
                        for stations in centred_branches(xs, pitch):
                            radius = reach(
                                shape, [(cx + s, cy + offset) for s in stations]
                            )
                            if radius <= spec["max_plan_distance_m"] + 1e-8:
                                yield dict(
                                    angle=angle,
                                    centre=(ca * cx - sa * cy, sa * cx + ca * cy),
                                    stations=stations,
                                    bands=bands,
                                    offset=offset,
                                    radius=radius,
                                    aligned=True,
                                )
                    radius = reach(shape, [(cx + s, cy + offset) for s in xs])
                    if radius > spec["max_plan_distance_m"] + 1e-8:
                        continue
                    yield dict(
                        angle=angle,
                        centre=(ca * cx - sa * cy, sa * cx + ca * cy),
                        stations=xs,
                        bands=bands,
                        offset=offset,
                        radius=radius,
                    )
                    # Keep every outlet fixed. Rebuild both flow trees when
                    # moving the cabinet to an end station to clear services.
                    if end_feed and n > 1:
                        for shift in (xs[0], xs[-1]):
                            yield dict(
                                angle=angle,
                                centre=(
                                    ca * (cx + shift) - sa * cy,
                                    sa * (cx + shift) + ca * cy,
                                ),
                                stations=[v - shift for v in xs],
                                bands=bands,
                                offset=offset,
                                radius=radius,
                                shift_m=shift,
                            )


def retained_pairs(shape, count, unit, spec, anchor):
    """Keep the cabinet centre and cross-feed two terminals directly from a tee.

    The branch ports now land on opposite sides of a terminal row. Derive
    both spools from the selected envelopes in the cabinet's own frame.
    """
    if count not in (1, 2):
        return
    x, y = anchor["xyz"][:2]
    neck = spec["terminal"]["size"]
    joint = spec["joint"]["size"]
    gap = spec["clearance"]["clearance_m"]
    spool = max(gap, spec["min_run_m"])
    other = joint if count == 2 else neck
    base = max((unit["size"][1] + other[1]) / 2 + spool, spec["min_separation_m"] / 2)
    start = (neck[0] + joint[0]) / 2 + spool
    pitch = spool / 2
    # A later load order can undo a previous half turn.
    for angle in (anchor["angle"] % math.tau, (anchor["angle"] + math.pi) % math.tau):
        c, s = math.cos(angle), math.sin(angle)
        for height in (base, base + pitch, base + 2 * pitch):
            for span in [start + i * pitch for i in range(5)] if count == 2 else [0]:
                stations = [-span, span] if span else [0.0]
                points = [
                    (x + c * u - s * height, y + s * u + c * height) for u in stations
                ]
                if not all(shape.contains(sh.Point(p)) for p in points):
                    continue
                radius = reach(shape, points)
                if radius <= spec["max_plan_distance_m"] + 1e-8:
                    yield dict(
                        centre=(x, y),
                        angle=angle,
                        stations=stations,
                        bands=[height] if span else [],
                        offset=height,
                        radius=radius,
                        cross_feed=bool(span),
                    )


def make(room, index, spec, unit, place, tree, z):
    """Emit the normal editable design schema, with one mark per physical part."""
    angle = place["angle"]
    c, s = math.cos(angle), math.sin(angle)
    x0, y0 = place["centre"]

    def point(x, y):
        return [x0 + c * x - s * y, y0 + s * x + c * y, z]

    def item(kind, data, p):
        return dict(
            kind=kind,
            xyz=point(*p),
            angle=angle,
            selection=data["selection"],
            size=data["size"],
            floor=room["floor"],
        )

    suffix = f"{index:02d}"
    ahu = "U" + suffix
    root = (0.0, 0.0)
    nodes = {ahu: item("AHU", unit, root)}
    circuits = {}
    ends = [(v, place["offset"]) for v in place["stations"]]
    device = spec["terminal"]
    by_end = {b: f for (_, b), f in tree.items()}
    predicted = {}
    for sign, prefix, service in ((1, "S", "S"), (-1, "R", "E")):
        tags = {root: ahu}
        for i, p in enumerate(ends):
            mark = prefix + suffix + chr(65 + i)
            tags[p] = mark
            x, y = p
            nodes[mark] = dict(
                item("terminal", device, (x, y * sign)),
                room=room["key"],
                label=point(x + device["size"][0] / 2 + 0.19, y * sign),
                duty_m3h=by_end[p],
                loss_pa=device["loss_pa"],
            )
        for j, p in enumerate(sorted(set(by_end) - set(ends)), 1):
            mark = "J" + prefix + suffix + "." + str(j)
            tags[p] = mark
            nodes[mark] = item("joint", spec["joint"], (p[0], sign * p[1]))
        ducts = {}
        for (a, b), value in sorted(tree.items()):
            tail, head = (a, b) if sign == 1 else (b, a)
            mark = "D" + tags[b]
            ducts[mark] = dict(a=tags[tail], b=tags[head], k=spec["run_k"])
            predicted[mark] = value
        settings = {k: unit[k] for k in ("available_pa", "reserve_pa", "fixed_pa")}
        circuits[prefix + suffix] = dict(
            unit=ahu, system=service, ducts=ducts, **settings
        )
    return dict(nodes=nodes, circuits=circuits), predicted
