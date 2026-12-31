"""Route a dedicated extract to a clear external wall, directly or through one room."""

from collections import Counter
import math
import shapely as sh

from bsa.plant import bank_exhaust, bank_exhaust_route as route
from .sanitary import walls
from .ventilation_geometry import opening


def external(record):
    return {
        x["wall"]
        for x in record["wall_boundaries"]
        if x["kind"] == "PHYSICAL" and x["boundary"] == "EXTERNAL"
    }


def walk(room, study, scope, lookup):
    home = scope["rooms"][room["guid"]]
    for uid in sorted(external(home) - set(study["protected"])):
        if uid in lookup:
            yield lookup[uid], None, None
    permitted = walls(home) & set(study["partitions"])
    for guid in study["through"]:
        via = scope["rooms"][guid]
        for uid in sorted(walls(via) & permitted):
            for exit_id in sorted(external(via) - set(study["protected"])):
                if exit_id in lookup:
                    yield lookup[uid], lookup[guid], lookup[exit_id]


def extend(cut, sign, face, via, exit_wall, air):
    """Keep the same section throughout the transit room and verify both jambs."""
    axis = cut["axis"]
    cross = 1 - axis
    s = cut["centre_m"][cross]
    z = cut["centre_m"][2]
    edge = exit_wall["p"].bounds
    outside = edge[axis if sign == 1 else axis + 2]
    gap = air["clearance_m"]
    depth = edge[axis + 2] - edge[axis]
    rise = cut["opening_m"] / 2
    pad = rise + gap
    inner = face + sign * cut["depth_m"]
    if (
        not exit_wall["p"].equals(exit_wall["p"].envelope)
        or (outside - inner) * sign < 2 * pad
        or depth <= 0
        or edge[cross] + pad > s
        or s > edge[cross + 2] - pad
        or z - rise < exit_wall["z"] + gap
        or z + rise + air["opening_head_m"] > exit_wall["z"] + exit_wall["h"]
        or z - rise < via["z"] + air["free_m"]
        or z + pad > via["z"] + via["h"]
    ):
        return
    band = (
        sh.box(inner, s - pad, outside, s + pad)
        if not axis
        else sh.box(s - pad, inner, s + pad, outside)
    )
    if not via["p"].buffer(0.0001).covers(band):
        return
    pos = cut["centre_m"].copy()
    pos[axis] = round(outside + sign * depth / 2, 6)
    outer = dict(
        cut,
        wall=exit_wall["id"],
        guid=exit_wall["guid"],
        depth_m=round(depth, 6),
        centre_m=pos,
    )
    return outer, outside


def enumerate_cuts(entry, study, scope, scene, lookup, air, spec, refine):
    room = lookup[entry["guid"]]
    for wall, via, facade in walk(room, study, scope, lookup):
        for mm in sorted(spec["duct_mm"]):
            for cut, sign, face in route.candidates(
                room, wall, scene, spec, air, mm, refine=refine
            ):
                cut["duct"] = "B" + entry["terminal"]
                if via is None:
                    yield cut, sign, face, mm, spec, {}, set()
                    continue
                result = extend(cut, sign, face, via, facade, air)
                if not result:
                    continue
                outer, exterior = result
                if not clear_exit(outer, scene, air["clearance_m"]):
                    continue
                spec2 = dict(
                    spec, room_offset_m=spec["room_offset_m"] + abs(exterior - face)
                )
                extra = dict(
                    partition=dict(cut, probe="IP" + entry["terminal"][2:]),
                    via=via["guid"],
                )
                yield (
                    outer,
                    sign,
                    exterior,
                    mm,
                    spec2,
                    extra,
                    {cut["guid"], via["guid"]},
                )


def clear_exit(cut, scene, gap):
    low, high, outline = opening(cut)
    return not any(
        t["category"] != "area"
        and t["guid"] != cut["guid"]
        and min(high, t["z"] + t["h"]) > max(low, t["z"]) - gap
        and outline.distance(t["p"]) < gap
        for t in scene
    )


def variants(entry, scope, scene, air, spec, index, lookup, *, study, refine=False):
    room = lookup[entry["guid"]]
    choices = []
    errors = Counter()
    for cut, sign, face, mm, local, extra, passing in enumerate_cuts(
        entry, study, scope, scene, lookup, air, spec, refine
    ):
        for offset in sorted(spec["fan_offsets_m"]):
            for fan in spec["fans"]:
                try:
                    net = route.geometry(
                        entry, cut, sign, face, local, fan, offset, mm, air
                    )
                    outlet = net["nodes"][entry["terminal"]]["xyz"]
                    if (
                        math.dist(outlet, entry["transfer"]["centre_m"])
                        < entry["minimum_throw_m"]
                    ):
                        raise ValueError("Transfer short circuit")
                    duty = bank_exhaust.evaluate(entry, net, air, fan)
                    c = dict(
                        entry=entry,
                        network=net,
                        cut=cut,
                        duty=duty,
                        fan_offset_m=offset,
                        **extra,
                    )
                    parts = list(
                        route.solids(
                            c, spec, hood_travel=air.get("hood_tolerance_m", 0)
                        )
                    )
                    route.screen(
                        parts, entry, room, cut, scene, index, air, passing=passing
                    )
                except ValueError as exc:
                    errors[str(exc)] += 1
                    continue
                rank = (
                    len(passing),
                    sum(d["m"] for d in net["ducts"].values()),
                    mm,
                    duty["clean_w"],
                )
                choices.append((rank, c, parts))
    if not choices:
        raise route.NoWallPath(
            f"No sanitary path for {entry['guid']} / {errors.most_common(4)}"
        )
    return [(c, parts) for _, c, parts in sorted(choices, key=lambda t: t[0])]
