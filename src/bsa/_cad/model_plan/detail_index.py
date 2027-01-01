"""Each drawn duct belongs to one detail. Large groups split spatially, never through a run."""

from ..readback.envelopes import corners
from ..readback.groups import groups
from .schedule import AIR

CAPACITY = 16
SCALES = (10, 25, 50, 100, 200, 250, 500)


def _positions(element):
    yield from element.axis_m
    yield from corners(element)
    if element.origin_m:
        yield element.origin_m
    yield from (p.origin_m for p in element.ports if p.origin_m)


def _bounds(owners, elements):
    points = [p for uid in owners for p in _positions(elements[uid])]
    xs, ys = zip(*[p[:2] for p in points], strict=True)
    return min(xs), min(ys), max(xs), max(ys)


def _scale(bounds):
    x0, y0, x1, y1 = bounds
    for s in SCALES:
        if x1 - x0 <= 0.263 * s and y1 - y0 <= 0.160 * s:
            return s
    return None


def _divide(runs, owners, elements, graph):
    bounds = _bounds(owners, elements)
    scale = _scale(bounds)
    if not scale and len(runs) == 1:
        raise ValueError("A duct run exceeds the available detail window")
    if scale and len(runs) <= CAPACITY and (scale <= 50 or len(runs) == 1):
        yield dict(ducts=sorted(runs), owners=sorted(owners), scale=scale, bounds_m=bounds)
        return
    # Preserve whole runs and their adjacent devices. No assumed run continues across sheets.
    a, b, c, d = bounds
    axis = 0 if (c - a) * 160 >= (d - b) * 263 else 1

    def key(uid):
        coords = [p[axis] for p in elements[uid].axis_m]
        return (min(coords) + max(coords), uid)

    ordered = sorted(runs, key=key)
    mid = len(ordered) // 2
    for half in (ordered[:mid], ordered[mid:]):
        near = {n for u in half for n in graph[u] if n in owners and n not in runs}
        yield from _divide(set(half), near.union(half), elements, graph)


def assign(model, schedule, first):
    elements = {e.uid: e for e in model.elements}
    rows = {r["uid"]: r for r in schedule["inlets"] if elements[r["uid"]].axis_m}
    eligible = {
        uid
        for uid, e in elements.items()
        if uid in rows
        or (
            e.role in ("fitting", "accessory", "terminal", "equipment")
            and any(p.service in AIR for p in e.ports)
        )
    }
    graph, components = groups(model, owners=eligible, services=AIR)
    views = []
    for owners in components:
        runs = set(rows).intersection(owners)
        if runs:
            views.extend(_divide(runs, owners, elements, graph))
    views.sort(key=lambda v: min(rows[u]["ref"] for u in v["ducts"]))
    for i, view in enumerate(views, first):
        view.update(
            page=i,
            refs=sorted(rows[u]["ref"] for u in view["ducts"]),
            grids=sorted({rows[u]["grid"] for u in view["ducts"] if rows[u]["grid"]}),
        )
    return views


def index(model, schedule, first):
    """The sheet number is a foreign key from each available inlet row to its view."""
    details = assign(model, schedule, first)
    lookup = {uid: d["page"] for d in details for uid in d["ducts"]}
    for row in schedule["inlets"]:
        row["detail"] = lookup.get(row["uid"])
        if not row["detail"]:
            schedule["issues"].append(dict(reason="no_detail_axis", uid=row["uid"], ref=row["ref"]))
    schedule["details"] = details
    return len(details)
