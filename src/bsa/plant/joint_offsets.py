"""Fit paired bends with fixed outer endpoints and a bounded change in route."""

from collections import defaultdict
from math import dist, radians, tan

from . import interference


def move(point, vector, mm):
    return [x + d * mm / 1000 for x, d in zip(point, vector, strict=True)]


def unit(a, b):
    return [(y - x) / dist(a, b) for x, y in zip(a, b, strict=True)]


def candidate(rows, bridge, items, shifts, angles):
    ends = []
    for row, shift, angle in zip(rows, shifts, angles, strict=True):
        spec = row["sweep"]
        if (
            not -spec.get("max_translation_mm", 0) - 1e-6
            <= shift
            <= spec.get("max_pullback_mm", spec.get("max_translation_mm", 0)) + 1e-6
        ):
            return
        out = next(p for p in row["ports"] if p["mark"] != bridge)
        ray = [-n for n in out["normal"]]
        take = spec["radius_mm"] * tan(radians(angle / 2)) + spec["tail_mm"]
        far = max(items[out["mark"]]["axis_m"], key=lambda x: dist(x, out["point"]))
        if (
            dist(far, out["point"]) * 1000
            < shift + take + spec["minimum_straight_mm"] - 1e-5
        ):
            return
        ends.append(
            dict(
                vertex_m=move(out["point"], ray, shift),
                pullback_mm=max(0, shift),
                extension_mm=max(0, -shift),
                angle_deg=angle,
                takeout_mm=take,
                outer=out["mark"],
                bridge=bridge,
            )
        )
    length = dist(*(e["vertex_m"] for e in ends)) * 1000
    residual = length - sum(e["takeout_mm"] for e in ends)
    if residual < max(r["sweep"]["minimum_straight_mm"] for r in rows) - 1e-5:
        return
    for i, e in enumerate(ends):
        rays = {bridge: unit(e["vertex_m"], ends[1 - i]["vertex_m"])}
        rays[e["outer"]] = [
            -v for p in rows[i]["ports"] if p["mark"] == e["outer"] for v in p["normal"]
        ]
        e["mate"] = rows[1 - i]["id"]
        e["faces"] = {
            mark: dict(ray=ray, point=move(e["vertex_m"], ray, e["takeout_mm"]))
            for mark, ray in rays.items()
        }
    return ends


def pairs(work, items):
    incidence = defaultdict(list)
    for row in work:
        for k in row["members"]:
            incidence[k].append(row)
    for bridge, rows in sorted(incidence.items()):
        if len(rows) != 2 or any("sweep" not in r for r in rows):
            continue
        outer = [p for r in rows for p in r["ports"] if p["mark"] != bridge]
        if any(
            sum("sweep" in entry for entry in incidence[p["mark"]]) != 1 for p in outer
        ):
            continue
        width = dist(*items[bridge]["axis_m"]) * 1000
        normal = sum(r["sweep"]["radius_mm"] + r["sweep"]["tail_mm"] for r in rows)
        if all("max_translation_mm" in r["sweep"] for r in rows):
            # Translate the bridge parallel to itself. A U turn lengthens both
            # ends. An S turn borrows available straight from the other end.
            sense = 1 if dist(outer[0]["normal"], outer[1]["normal"]) < 1e-9 else -1
            if dist(outer[0]["normal"], [sense * d for d in outer[1]["normal"]]) > 1e-9:
                continue
            needs = [
                spec["radius_mm"]
                + spec["tail_mm"]
                + spec["minimum_straight_mm"]
                - dist(*items[p["mark"]]["axis_m"]) * 1000
                for p, spec in zip(outer, [r["sweep"] for r in rows], strict=True)
            ]
            if max(needs) > 1e-5:
                shift = -needs[0] if needs[0] >= needs[1] else -sense * needs[1]
                proposal = candidate(
                    rows, bridge, items, [shift, sense * shift], [90, 90]
                )
                if proposal:
                    yield rows, proposal
            continue
        if any("max_pullback_mm" not in r["sweep"] for r in rows):
            continue
        if (
            width
            >= normal + max(r["sweep"]["minimum_straight_mm"] for r in rows) - 1e-5
        ):
            continue
        dot = sum(
            x * y for x, y in zip(outer[0]["normal"], outer[1]["normal"], strict=True)
        )
        options = []
        allowed = set.intersection(
            *(set(r["sweep"]["offset_angles_deg"]) for r in rows)
        )
        for angle in sorted(allowed, reverse=True):
            pull = width / tan(radians(angle))
            if abs(dot) < 1e-9:
                options.extend([((pull, 0), (angle, 90)), ((0, pull), (90, angle))])
            elif dot < -1 + 1e-9:
                options.extend(
                    [((x, pull - x), (angle, angle)) for x in (pull / 2, pull, 0)]
                )
        for shifts, angles in options:
            proposal = candidate(rows, bridge, items, shifts, angles)
            if proposal:
                yield rows, proposal
                break


def redesign(work, items, elements):
    """Return only paired edits that fit and add no straight overlap witness."""
    changes = {}
    axes = {}
    for rows, proposal in pairs(work, items):
        for row, part in zip(rows, proposal, strict=True):
            changes[row["id"]] = part
            for p in row["ports"]:
                mark = p["mark"]
                axis = axes.setdefault(mark, list(items[mark]["axis_m"]))
                i = min(
                    range(2), key=lambda i: dist(items[mark]["axis_m"][i], p["point"])
                )
                axis[i] = part["faces"][mark]["point"]
    if not axes:
        return
    revised = [
        dict(e, axis_m=axes[e["mark"]], length_m=dist(*axes[e["mark"]]))
        if e["mark"] in axes
        else e
        for e in elements
    ]
    hits = interference.native(revised)
    # An existing stock tee/elbow still occupies its common point before
    # Revit trims it. Its far end cannot change the offset. Verify all pairs
    # without exceptions on the final readback.
    stock = {
        frozenset((a, b))
        for r in work
        if "sweep" not in r and r["kind"] in ("tee", "elbow")
        for a in r["members"]
        for b in r["members"]
        if a != b
    }
    blocked = {
        m
        for hit in hits["overlaps"]
        if frozenset(hit["marks"]) not in stock
        for m in hit["marks"]
    }
    blocked.update(s["mark"] for s in hits["skipped"])
    for tag, c in list(changes.items()):
        if set(c["faces"]) & blocked:
            changes.pop(tag, None)
            changes.pop(c["mate"], None)
    for row in work:
        if row["id"] in changes:
            row["offset"] = changes[row["id"]]
