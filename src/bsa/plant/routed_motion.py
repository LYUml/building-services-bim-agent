"""Propagate terminal moves along the original duct axes before resizing.

A straight spool can change length. Its two connection faces must undergo
the same translation normal to the spool. At a right-angle joint these
two constraints are independent. Unconstrained motion stays zero.
"""

from collections import defaultdict
import math


def _difference(a, b):
    return [x - y for x, y in zip(a, b, strict=True)]


def _add(a, b):
    return [x + y for x, y in zip(a, b, strict=True)]


def _projection(u, v):
    return math.fsum(x * y for x, y in zip(u, v, strict=True))


def _line(run):
    vector = _difference(run["end"], run["start"])
    return [v / run["m"] for v in vector]


def displaced(plan, targets, fixed=()):
    """Resolve simultaneous moves. Equipment, risers and other terminals stay fixed."""
    nodes, ducts = plan["nodes"], plan["ducts"]
    joints = {name for name, item in nodes.items() if item["kind"] == "joint"}
    if (
        not isinstance(fixed, (list, tuple))
        or any(not isinstance(v, str) or v not in joints for v in fixed)
        or len(set(fixed)) != len(fixed)
    ):
        raise ValueError("Expected unique fixed joint marks from the preceding issue")
    free = joints.difference(fixed)
    shifts = {k: _difference(xyz, nodes[k]["xyz"]) for k, xyz in targets.items()}
    zero = (0.0, 0.0, 0.0)
    if not any(math.hypot(*v) > 0 for v in shifts.values()):
        return {}
    connected = defaultdict(list)
    horizontal = {}
    for name, run in ducts.items():
        x, y, z = _line(run)
        if abs(z) > 1e-8:
            # Keep all riser penetrations in place. A terminal can still
            # move along a vertical spool, provided it stays on that axis.
            free.difference_update([run["a"], run["b"]])
        else:
            horizontal[name] = (-y, x, 0.0)
            for end in (run["a"], run["b"]):
                connected[end].append(name)

    seen = set()
    for origin, normal in sorted(horizontal.items()):
        if origin in seen:
            continue
        # Connected parallel spools share one transverse displacement.
        todo, members = [origin], set()
        seen.add(origin)
        while todo:
            run = ducts[todo.pop()]
            for mark in (run["a"], run["b"]):
                members.add(mark)
                if mark in free:
                    for name in connected[mark]:
                        if (
                            name not in seen
                            and abs(_projection(normal, horizontal[name])) > 1 - 1e-10
                        ):
                            todo.append(name)
                            seen.add(name)
        anchors = sorted(members - free)
        if not anchors:
            continue
        anchor = anchors[0]
        amount = _projection(normal, shifts.get(anchor, zero))
        for mark in anchors[1:]:
            if abs(_projection(normal, shifts.get(mark, zero)) - amount) > 1e-8:
                raise ValueError(
                    f"Conflicting transverse travel at {anchor} and {mark} along {origin}"
                )
        if abs(amount) > 1e-9:
            offset = [v * amount for v in normal]
            for mark in sorted(members & free):
                shifts[mark] = _add(shifts.get(mark, zero), offset)

    # Recheck all axes, including vertical alignment and the original order
    # of the ports. A reversed run must never be reconnected on another face.
    for key, run in ducts.items():
        u = _add(run["start"], shifts.get(run["a"], zero))
        v = _add(run["end"], shifts.get(run["b"], zero))
        axis = _line(run)
        vec = _difference(v, u)
        length = _projection(vec, axis)
        if length < 0.00254 or math.dist(vec, [t * length for t in axis]) > 1e-8:
            raise ValueError(
                "Travel would reverse, shorten below minimum or tilt " + key
            )
    return {k: v for k, v in shifts.items() if k in free}


def move_joints(source, plan, targets, fixed=()):
    """Translate fittings and eccentric connection faces in the new source only."""
    shifts = displaced(plan, targets, fixed)
    for mark, offset in shifts.items():
        node = source["nodes"][mark]
        node["xyz"] = _add(node["xyz"], offset)
    for cfg in source["circuits"].values():
        for link in cfg["ducts"].values():
            for key, face in (("a", "start"), ("b", "end")):
                if face in link and link[key] in shifts:
                    link[face] = _add(link[face], shifts[link[key]])


def observed(old, plan, initial, current, order, *, dropped=None):
    """Audit the issued offsets against the old source and the change instruction."""
    targets = {k: v["xyz"] for k, v in order["terminals"].items() if "xyz" in v}
    expected = displaced(old, targets, order.get("fixed_joints", []))
    for key, amount in (dropped or {}).items():
        if old["nodes"][key]["kind"] == "joint":
            expected[key] = [0.0, 0.0, -amount]
    moves = {}
    for mark, item in old["nodes"].items():
        if item["kind"] != "joint":
            continue
        a, b = (row["items"][mark] for row in (initial, current))
        target = _add(item["xyz"], expected.get(mark, (0, 0, 0)))
        if (
            a.get("pinned")
            or b.get("pinned")
            or not math.dist(item["xyz"], a["xyz"]) <= 1e-5
            or not math.dist(target, plan["nodes"][mark]["xyz"]) <= 1e-8
            or not math.dist(target, b["xyz"]) <= 1e-5
        ):
            raise ValueError("Unexpected native joint movement at " + mark)
        if mark in expected:
            runs = sorted(
                k for k, r in plan["ducts"].items() if mark in (r["a"], r["b"])
            )
            moves[mark] = dict(before=a["xyz"], after=b["xyz"], ducts=runs)
    return moves
