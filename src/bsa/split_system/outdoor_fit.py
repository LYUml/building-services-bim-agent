"""Re-select cooling installations when they block dedicated outdoor air paths."""

import math

import numpy as np
import shapely as sh

from bsa.field import spaces
from . import joint, outdoor_air as outdoor, sound


def pool(m, b, zone):
    """Test wall openings, duct sizes, fan capacity and far field before re-selection."""
    air, spec = outdoor.parameters(b)
    by = spaces.parse(m)
    level = next(r["floor"] for r in m["zones"] if r["key"] == zone)
    scene = by[level]
    index = sh.STRtree([s["p"] for s in scene])
    lookup = {s["guid"]: s for s in scene}
    cfg = b["split"]
    nearest = sound.receiver_field(sound.survey_windows(by, level, cfg), cfg)
    fans = {f["id"]: f for f in spec["fans"]}
    groups = {}
    for entry in outdoor.entries(m, b).values():
        if entry["zone"] != zone:
            continue
        group = []
        for c, parts in outdoor.variants(
            m, entry, scene, air, spec, index, lookup, refine=True
        ):
            try:
                outdoor.duty_and_clearance(c, fans, air, nearest, cfg)
            except ValueError:
                continue
            if any(
                min(math.dist(loc, p) for p in nearest(loc)) < cfg["far_field_m"]
                for loc in (outdoor.point(c, "fan"), outdoor.point(c, "hood"))
            ):
                continue
            cuts = [outdoor.opening(cut)[2] for cut in outdoor.openings(c)]
            group.append(
                (
                    c,
                    sh.union_all([s[1] for s in parts] + cuts),
                )
            )
        if not group:
            raise ValueError(
                "No alternative wall location with adequate pressure and receiver distance for "
                + entry["terminal"]
            )
        groups[entry["terminal"] if entry.get("sanitary") else entry["code"]] = group
    return air, groups


def compatible(item, entries, air):
    """Find a reserved route pair around the candidate. Full replay checks neighbours."""
    coords = item["row"]["coords"]
    pos = item["row"]["services"]["outdoor_xyz"]
    gap = air["clearance_m"]
    viable = {}
    for code, options in entries.items():
        clear = []
        for circuit, shape in options:
            pt = outdoor.point(circuit, "terminal")[:2]
            if (
                min(math.dist(pt, coords[:2]), math.dist(pt, coords[2:]))
                < air["terminal_spacing_m"]
            ):
                continue
            if (
                code == "S"
                and math.dist(outdoor.point(circuit, "hood")[:2], pos[:2])
                < air["minimum_discharge_spacing_m"]
            ):
                continue
            clear.append((circuit, shape))
        if not clear:
            return False
        clash = sh.dwithin(
            item["footprint"], np.array([s for _, s in clear], dtype=object), gap
        )
        viable[code] = [c for c, hit in zip(clear, clash, strict=True) if not hit]
        if not viable[code]:
            return False
    return any(
        outdoor.separate(s, x, air)
        and not sh.dwithin(left, right, gap)
        and all(
            any(
                outdoor.separate(s, w, air)
                and outdoor.separate(x, w, air)
                and not sh.dwithin(left, shape, gap)
                and not sh.dwithin(right, shape, gap)
                for w, shape in values
            )
            for k, values in viable.items()
            if k not in ("S", "X")
        )
        for s, left in viable["S"]
        for x, right in viable["X"]
    )


def check(m, b, chosen, *, prior=None):
    regions = m["zones"]
    if "parallel_service" in b["split"]:
        from . import service_zones

        regions = [
            p["zone"]
            for p in service_zones.mapping(regions, b, [v["choice"] for v in chosen])
        ]
    rows = [v["row"] for v in chosen]
    routes = {v["row"]["key"]: v["route"] for v in chosen}
    return outdoor.plan(m, b, regions, rows, routes, prior=prior)


def choose(m, b, groups, *, preserve):
    """Prune a blocked room once. Retain the original joint objectives and hard limits."""
    selected = list(groups)
    attempts = {}
    while True:
        chosen, work = joint.choose(
            selected,
            b["split"]["window_dba"],
            preserve=preserve,
            protect_flow=not preserve,
        )
        try:
            check(m, b, chosen)
        except outdoor.NoPair as exc:
            if exc.zone in attempts:
                raise ValueError(
                    "Outdoor air and cooling remain incompatible after re-selection for "
                    + exc.zone
                    + " / "
                    + str(exc)
                ) from exc
            air, entries = pool(m, b, exc.zone)
            changed = {}
            for i, c in enumerate(chosen):
                key = c["choice"]["key"]
                if c["choice"].get("zone_key", key) != exc.zone:
                    continue
                options = [v for v in selected[i] if v["ok"]]
                keep = [v for v in options if compatible(v, entries, air)]
                if not keep:
                    raise ValueError(
                        "No coordinated cooling and ventilation option for "
                        + key
                        + " / "
                        + str(exc)
                    ) from exc
                changed[key] = dict(
                    original=c["choice"], candidates=len(options), compatible=len(keep)
                )
                selected[i] = keep
            if not changed:
                raise ValueError(
                    "Missing installation for blocked room " + exc.zone
                ) from exc
            attempts[exc.zone] = dict(reason=str(exc), installations=changed)
            continue
        if attempts:
            work["ventilation_reselection"] = attempts
        return chosen, work
