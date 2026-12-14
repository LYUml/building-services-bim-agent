"""Fit paired bends with fixed outer endpoints and a bounded change in route."""

from collections import Counter, defaultdict
from itertools import product
import math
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
        width = dist(*items[bridge]["axis_m"]) * 1000
        normal = sum(r["sweep"]["radius_mm"] + r["sweep"]["tail_mm"] for r in rows)
        if all("max_translation_mm" in r["sweep"] for r in rows):
            if any(
                sum("sweep" in entry for entry in incidence[p["mark"]]) != 1
                for p in outer
            ):
                continue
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
                    yield rows, [proposal]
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
        choices = [
            c
            for shifts, angles in options
            if (c := candidate(rows, bridge, items, shifts, angles))
        ]
        if choices:
            yield rows, choices


def interacting(options):
    """Group all turn choices affecting either end of the same straight."""
    index = defaultdict(list)
    for i, (rows, _) in enumerate(options):
        for row in rows:
            for mark in row["members"]:
                index[mark].append(i)
    remaining = set(range(len(options)))
    for first in range(len(options)):
        if first not in remaining:
            continue
        todo = [first]
        group = []
        while todo:
            i = todo.pop()
            if i not in remaining:
                continue
            remaining.remove(i)
            group.append(i)
            for row in options[i][0]:
                for m in row["members"]:
                    todo.extend(index[m])
        yield [options[i] for i in sorted(group)]


def axes_for(changes, rows, items, neighbors):
    """Reject a reversed or over-trimmed straight before touching the host."""
    axes = {}
    for tag, part in changes.items():
        for p in rows[tag]["ports"]:
            mark = p["mark"]
            axis = axes.setdefault(mark, list(items[mark]["axis_m"]))
            i = min(range(2), key=lambda i: dist(items[mark]["axis_m"][i], p["point"]))
            axis[i] = part["faces"][mark]["point"]
    for mark, axis in axes.items():
        # A sweep outside this group still needs its specified takeout.
        length = dist(*axis) * 1000
        cap = 0
        for tag in neighbors[mark]:
            spec = rows[tag]["sweep"]
            cap = max(cap, spec["minimum_straight_mm"])
            if tag not in changes:
                length -= spec["radius_mm"] + spec["tail_mm"]
            else:
                face = changes[tag]["faces"][mark]
                far = max(axis, key=lambda p: dist(p, face["point"]))
                if (
                    length <= 0
                    or dist(far, face["point"]) <= 1e-8
                    or dist(unit(face["point"], far), face["ray"]) > 1e-6
                ):
                    return None, mark
        if length < cap - 1e-5:
            return None, mark
    return axes, None


def corridors(elements, axes, untrimmed):
    revised = [
        dict(e, axis_m=axes[e["mark"]], length_m=dist(*axes[e["mark"]]))
        if e["mark"] in axes
        else e
        for e in elements
    ]
    hits = interference.native(revised)
    for hit in hits["overlaps"]:
        if (
            any(mark in axes for mark in hit["marks"])
            and frozenset(hit["marks"]) not in untrimmed
        ):
            return dict(
                reason="straight overlap",
                marks=hit["marks"],
                witness_m=hit["witness_m"],
            )
    for row in hits["skipped"]:
        if row["mark"] in axes:
            return dict(reason="unverified straight", marks=[row["mark"]])


def redesign(work, items, elements, *, limit=1024):
    """Explore permitted paired changes together, checking shared straight budgets."""
    rows = {r["id"]: r for r in work}
    neighbors = defaultdict(list)
    for r in work:
        if "sweep" in r:
            for m in r["members"]:
                neighbors[m].append(r["id"])
    records = []
    accepted = {}
    for group in interacting(list(pairs(work, items))):
        tags = [r["id"] for pair, _ in group for r in pair]
        shared = {tag for tag, n in Counter(tags).items() if n > 1}
        # A middle bend can be common to two short runs. Altering just one
        # pair can leave enough straight for its unmodified neighbour.
        options = [
            proposals + [None] if any(r["id"] in shared for r in pair) else proposals
            for pair, proposals in group
        ]
        count = math.prod(len(seq) for seq in options)
        reasons = Counter()
        log = dict(
            joints=sorted(set(tags)),
            combinations=count,
            tried=0,
            selected=False,
            rejected=reasons,
        )
        records.append(log)
        for choice in product(*options):
            if log["tried"] == limit:
                log["hold"] = "Search limit reached"
                break
            log["tried"] += 1
            assignments = [
                (r["id"], part)
                for (pair, _), change in zip(group, choice, strict=True)
                if change
                for r, part in zip(pair, change, strict=True)
            ]
            selected = dict(assignments)
            if len(assignments) != len(selected) or any(
                not any(r["id"] in selected for r in pair) for pair, _ in group
            ):
                reasons["competing or untreated offsets"] += 1
                continue
            axes, short = axes_for(selected, rows, items, neighbors)
            if short:
                issue = dict(reason="insufficient shared straight", marks=[short])
            else:
                # Ignore only the common points of proposed fittings still
                # awaiting a trim. No exemptions survive native readback.
                untrimmed = {
                    frozenset((a, b))
                    for r in work
                    if r["id"] not in selected
                    and "offset" not in r
                    and r["kind"] in ("tee", "elbow")
                    for a in r["members"]
                    for b in r["members"]
                    if a != b
                }
                issue = corridors(elements, {**accepted, **axes}, untrimmed)
            if issue:
                reasons[issue["reason"]] += 1
                log.setdefault("first_rejection", issue)
                continue
            log["selected"] = True
            log["applied"] = sorted(selected)
            accepted.update(axes)
            for tag, part in selected.items():
                rows[tag]["offset"] = dict(part, batch=sorted(selected))
            break
        else:
            log["hold"] = "No combination passed the straight checks"
    return records
