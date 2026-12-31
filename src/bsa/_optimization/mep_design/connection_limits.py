"""Necessary cross-service separation limits from fixed candidate interface boxes.

One source per service and one terminal per served room are unavoidable.
Relax all relations between these independent groups. An actual routed
solution can have less separation, never more than this upper bound.
"""

from itertools import combinations, product

from bsa.design_inputs import number
from . import spatial


SERVICES = ("air", "water", "power")


def _endpoints(layers, room):
    choices = []
    for service, (layer, grid) in zip(SERVICES, layers, strict=True):
        if room is None:
            items = grid.sources.values()
        elif room in grid.outlets:
            items = (grid.terminals[uid] for uid in grid.outlets[room])
        else:
            continue
        options = []
        for item in sorted(items, key=lambda v: v["id"]):
            label = layer + "/" + item["id"]
            box = spatial.Box(label, tuple(item["box_min_m"]), tuple(item["box_max_m"]))
            source = dict(service=service, layer=layer, id=item["id"], room=item["room"],
                          node=item["node"], box_min_m=list(box.lo), box_max_m=list(box.hi))
            options.append((box, source))
        if not options:
            raise ValueError("Missing fixed interface candidates for " + service)
        choices.append(options)
    return choices


def _separation(a, b):
    measured = spatial.detail([a], [b], 0)
    return -1 if measured["failures"] else measured["minimum_gap_m"]


def _group(layers, room):
    choices = _endpoints(layers, room)
    if len(choices) < 2:
        return None
    distances = {}
    pairs = list(combinations(range(len(choices)), 2))
    for i, j in pairs:
        for (a, _), (b, _) in product(choices[i], choices[j]):
            distances[a.mark, b.mark] = _separation(a, b)
    best, tested, clear = -2, 0, 0
    for row in product(*choices):
        tested += 1
        marks = [v.mark for v, _ in row]
        minimum, x, y = min((distances[marks[i], marks[j]], marks[i], marks[j]) for i, j in pairs)
        clear += minimum >= 0
        if minimum > best:
            best, limiting, witness = minimum, [x, y], {v.mark: source for v, source in row}
    return dict(kind="source" if room is None else "terminal", room=room, tested=tested,
                without_overlap=clear, upper_m=best if clear else None, limiting=limiting, witness=witness)


def _planes(layers):
    rooms = sorted(set().union(*(grid.outlets for _, grid in layers)))
    sources = _group(layers, None)
    groups = [sources] + [entry for room in rooms if (entry := _group(layers, room))]
    bound = None if any(group["upper_m"] is None for group in groups) else min(g["upper_m"] for g in groups)
    return dict(layers={service: k for service, (k, _) in zip(SERVICES, layers, strict=True)},
                upper_m=bound, groups=groups,
                limiting_groups=[i for i, group in enumerate(groups) if group["upper_m"] == bound])


def assess(levels, requirements):
    """Each service occupies one plane. Choices in different planes cannot be mixed."""
    if set(levels) != set(SERVICES) or not all(levels.values()):
        raise ValueError("Supply air, water and power connection planes")
    ids = [name for layers in levels.values() for name in layers]
    if len(ids) != len(set(ids)):
        raise ValueError("Use distinct service plane IDs")
    requirements = tuple(requirements)
    if not requirements:
        raise ValueError("Specify the required service separation")
    for gap in requirements:
        number(gap, "requested clearance", minimum=0)
    planes = [_planes(group) for group in product(*(sorted(levels[name].items()) for name in SERVICES))]
    upper = max((group["upper_m"] for group in planes if group["upper_m"] is not None), default=None)
    checks = []
    for gap in requirements:
        possible = [i for i, group in enumerate(planes)
                    if group["upper_m"] is not None and group["upper_m"] >= gap - spatial.TOL]
        checks.append(dict(required_m=gap, not_ruled_out=possible,
                           status="not_ruled_out" if possible else "excluded_by_reserved_connections"))
    return dict(schema="bsa.reserved-connection-limits/1", upper_m=upper, tolerance_m=spatial.TOL,
                planes=planes, checks=checks, design_accepted=False,
                scope="Assumed connection reservations at the recorded positions only. Each group picks its "
                      "own most favourable placement. A null bound means every tuple overlaps in at least one "
                      "group. The recorded pair illustrates one such overlap. Routes, other groups, extra sources, "
                      "loads, installation and access can impose tighter limits. No clearance between installed "
                      "devices is inferred.")
