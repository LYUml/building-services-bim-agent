"""Coordinate open-platform heat pumps with both air streams and gravity drains."""

from collections import Counter
import math
import numpy as np
import shapely as sh

from bsa.split_system import sound
from . import bank_space, bank_drain, bank_erq, bank_exterior


def site(model, air):
    products = bank_erq.products(air)
    receivers = sound.receivers(
        [
            dict(e, p=sh.from_wkt(e["wkt"]))
            for e in model["elements"]
            if e["kind"] == "WINDOW"
        ]
    )
    if not receivers or len({r["id"] for r in receivers}) != len(receivers):
        raise ValueError(
            "Need identified window receptors on all IFC storeys for shared DX"
        )
    return products, receivers


def ports(node, sign, run, unit, cfg):
    x, y, z = node["xyz"]
    w, d, h = node["size"]
    width, depth, height = unit["size"]
    step = cfg["line_pitch_m"]
    base = z - h / 2
    low = base + cfg["first_tap_m"]
    if (
        node["angle"] != 0
        or low + step > base + min(h, height) - 0.05
        or min(w, width) < 0.1
    ):
        raise ValueError("Check DX tapping and cabinet face")
    edge = y + sign * d / 2
    back = edge + sign * run
    lines = {
        "L": dict(
            start=[x, edge, low],
            end=[x, back, low],
            od_mm=unit["liquid_mm"],
            wall_mm=unit["liquid_wall_mm"],
        ),
        "G": dict(
            start=[x, edge, low + step],
            end=[x, back, low + step],
            od_mm=unit["gas_mm"],
            wall_mm=unit["gas_wall_mm"],
        ),
    }
    return dict(
        xyz=[x, back + sign * depth / 2, base + height / 2],
        sign=sign,
        lines=lines,
        inventory=bank_erq.inventory(unit, run, cfg["internal_liquid_m"]),
    )


def footprint(v, cfg):
    x, y, z = v["xyz"]
    w, d, h = v["unit"]["size"]
    clearance = cfg["clearance_m"]
    line = v["lines"]["L"]
    # Reserve access on all faces and open sky over the condenser.
    cabinet = sh.box(
        x - w / 2 - clearance,
        y - d / 2 - clearance,
        x + w / 2 + clearance,
        y + d / 2 + clearance,
    )
    track = sh.LineString([line["start"][:2], line["end"][:2]]).buffer(
        0.055, cap_style="flat"
    )
    return [
        (cabinet, z - h / 2, math.inf),
        (track, line["start"][2] - 0.055, v["lines"]["G"]["start"][2] + 0.055),
    ]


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


def observe(choices, windows, cfg):
    pts = np.array([p["xyz"] for p in windows])
    fields = {}
    for name, item in choices.items():
        dist, levels = sound.contribution(
            item["xyz"], item["unit"]["cooling_lwa"], pts, 2
        )
        if np.min(dist) < cfg["near_field_m"]:
            raise ValueError("Unresolved near-field window for " + name)
        fields[name] = levels
    sums = sound.dbsum(list(fields.values()), axis=0)
    index = int(sums.argmax())
    if sums[index] > cfg["window_limit_dba"]:
        raise ValueError(
            "Coincident heat pumps exceed limit at " + windows[index]["id"]
        )
    return dict(
        peak_dba=float(sums[index]),
        critical=windows[index]["id"],
        limit_dba=cfg["window_limit_dba"],
        windows=[
            dict(
                r,
                contributions_dba={name: float(a[i]) for name, a in fields.items()},
                total_dba=float(sums[i]),
            )
            for i, r in enumerate(windows)
        ],
    )


def routes(banks, b, obstacles, scope, *, separate=None):
    """Backtrack through clashes, acoustic exceedances and lost drain access."""
    products, windows = scope
    air = b["shared_air"]
    cfg = air["heat_rejection"]
    margin = air["clearance_m"]
    balance = (
        bank_exterior.residual(banks, windows, cfg, separate)
        if "outdoor_sound" in cfg
        else None
    )
    pts = np.array([p["xyz"] for p in windows])
    solids = [p for bank in banks for p in bank_space.solids(bank["network"])]
    hoods = {
        key: v
        for bank in banks
        for key, v in bank["network"]["nodes"].items()
        if v["kind"] == "hood"
    }
    if separate:
        from . import bank_exhaust_route

        hoods.update(bank_exhaust_route.hoods(separate["circuits"]))
    options = {}
    rejected = Counter()
    for bank in banks:
        tag = "AH" + bank["tag"]
        node = bank["network"]["nodes"][tag]
        rows = products[bank["unit"]]
        # In this series the first compatible frame never has a higher Lw,
        # greater envelope or greater nominal duty than a later one.
        unit = rows[0]
        variants = []
        for run in sorted(set(cfg["runs_m"])):
            for sign in (1, -1):
                try:
                    v = ports(node, sign, run, unit, cfg)
                    v.update(
                        unit=unit,
                        outdoor="O" + tag,
                        eligible=[r["model"] for r in rows],
                    )
                    bounds = footprint(v, cfg)
                    conflict = blocked(bounds, solids, margin, tag) or blocked(
                        bounds, obstacles, margin, None
                    )
                    if conflict:
                        raise ValueError("access or route conflict with " + conflict)
                    x, y, _ = v["xyz"]
                    for key, h in hoods.items():
                        if math.dist((x, y), h["xyz"][:2]) < cfg["hood_separation_m"]:
                            raise ValueError("weather hood clearance " + key)
                    distance, level = sound.contribution(
                        v["xyz"], unit["cooling_lwa"], pts, 2
                    )
                    if min(distance) < cfg["near_field_m"]:
                        raise ValueError(
                            "near field at " + windows[int(distance.argmin())]["id"]
                        )
                    variants.append(
                        (v, bounds, 10.0 ** ((level - cfg["window_limit_dba"]) / 10))
                    )
                except ValueError as e:
                    rejected[tag + " / " + str(e)] += 1
        if not variants:
            raise ValueError(
                "No DX location for "
                + tag
                + " / "
                + next(k for k in rejected if k.startswith(tag + " /"))
            )
        options[tag] = variants

    order = sorted(options, key=lambda k: (len(options[k]), k))
    best = None
    limit = math.inf
    shortest = [0.0] * (len(order) + 1)
    for i in range(len(order) - 1, -1, -1):
        shortest[i] = (
            shortest[i + 1] + options[order[i]][0][0]["inventory"]["external_m"]
        )

    def place(index, taken, added, energy, length):
        nonlocal best, limit
        if length + shortest[index] >= limit:
            return
        if index == len(order):
            try:
                drainage = bank_drain.routes(banks, b, [*obstacles, *added])
            except ValueError as ex:
                rejected[str(ex)] += 1
                return
            best = dict(sorted(taken.items())), drainage
            limit = length
            return
        tag = order[index]
        for item, bounds, flux in options[tag]:
            cost = length + item["inventory"]["external_m"]
            if cost + shortest[index + 1] >= limit:
                break
            conflict = blocked(bounds, added, margin, None)
            if conflict:
                rejected[tag + " / clearance to " + conflict] += 1
                continue
            total = energy + flux
            if np.max(total) > 1:
                rejected[tag + " / sound at " + windows[int(total.argmax())]["id"]] += 1
                continue
            if balance is not None and np.any(total > balance):
                index_worst = int((total - balance).argmax())
                rejected[
                    tag + " / combined sound at " + windows[index_worst]["id"]
                ] += 1
                continue
            place(
                index + 1,
                {**taken, tag: item},
                [*added, *[(item["outdoor"], *part) for part in bounds]],
                total,
                cost,
            )

    place(0, {}, [], np.zeros(len(windows)), 0.0)
    if best is None:
        raise ValueError(
            "No simultaneous DX platform, drain and sound solution / "
            + str(rejected.most_common(3))
        )
    chosen, drainage = best
    dx = dict(
        pairs=chosen,
        acoustics=observe(chosen, windows, cfg),
        rejected=dict(rejected),
        sources=bank_erq.SOURCES,
        scope=bank_erq.SCOPE,
        boundary=bank_erq.SERVICE,
        assumptions=cfg,
        verified_capacity=False,
        field_verified=False,
    )
    if balance is not None:
        dx["combined"] = bank_exterior.evaluate(banks, chosen, windows, cfg, separate)
    return dict(heat_rejection=dx, condensate=drainage)


def install(a, plan):
    if "heat_rejection" not in plan:
        return a
    for name, v in plan["heat_rejection"]["pairs"].items():
        handler = a["nodes"][name]
        model = v["unit"]
        sign = v["sign"]
        outdoor = v["outdoor"]
        equipment = dict(
            kind="outdoor",
            size=model["size"],
            angle=0.0,
            xyz=v["xyz"],
            floor=handler["floor"],
            selection=model["model"],
            pipe_ports=[],
        )
        a["services"]["equipment"][outdoor] = equipment
        for service, line in v["lines"].items():
            size = line["od_mm"]
            for item, key, direction in (
                (handler, "start", sign),
                (equipment, "end", -sign),
            ):
                loc = [x - y for x, y in zip(line[key], item["xyz"], strict=True)]
                item["pipe_ports"].append([service, loc, [direction, 0.0], size])
            a["services"]["pipes"][service + name] = dict(
                a=name,
                b=outdoor,
                floor=handler["floor"],
                start=line["start"],
                end=line["end"],
                nominal_mm=size,
                od_mm=size,
                bore_mm=size - 2 * line["wall_mm"],
                service=service,
            )
    return a


def review(m, b, live_banks, plan, items, *, separate=None):
    """After the physical port trace, rebuild both services and receiver levels."""
    from copy import deepcopy
    from bsa.split_system.audit import compare

    air = b["shared_air"]
    cfg = air["heat_rejection"]
    products, windows = site(m, air)
    pred = plan["heat_rejection"]
    pairs = deepcopy(pred["pairs"])
    actual = {"AH" + bank["tag"]: bank for bank in live_banks}
    if pairs.keys() != actual.keys():
        raise ValueError("DX coverage differs from reopened air handlers")
    for tag, v in pairs.items():
        bank = actual[tag]
        unit = products[bank["unit"]][0]
        outdoor = "O" + tag
        if (
            v["outdoor"] != outdoor
            or v["unit"] != unit
            or items[outdoor]["comment"] != unit["model"]
        ):
            raise ValueError("Heat pump selection mismatch " + tag)
        length = items["L" + tag]["m"]
        if abs(length - items["G" + tag]["m"]) > 1e-6 or not any(
            abs(length - x) < 1e-6 for x in cfg["runs_m"]
        ):
            raise ValueError("Reopened pair lengths " + tag)
        node = bank["network"]["nodes"][tag]
        layout = ports(node, v["sign"], length, unit, cfg)
        if not compare(layout["xyz"], items[outdoor]["xyz"], 1e-6):
            raise ValueError("Reopened heat pump position " + tag)
        for service, line in layout["lines"].items():
            observed = items[service + tag]
            if (
                abs(observed["od_mm"] - line["od_mm"]) > 1e-5
                or abs(observed["bore_mm"] - line["od_mm"] + 2 * line["wall_mm"]) > 1e-5
                or abs(observed["start"][2] - observed["end"][2]) > 1e-6
                or not all(
                    compare(line[k], observed[k], 1e-6) for k in ("start", "end")
                )
            ):
                raise ValueError("Reopened refrigerant line " + service + tag)
            v["lines"][service].update(start=observed["start"], end=observed["end"])
        v.update(xyz=items[outdoor]["xyz"], inventory=layout["inventory"])
    result = observe(pairs, windows, cfg)
    if abs(result["peak_dba"] - pred["acoustics"]["peak_dba"]) > 1e-5:
        raise ValueError("Reopened outdoor noise differs")
    if ("outdoor_sound" in cfg) != ("combined" in pred):
        raise ValueError("Changed exterior sound scope")
    if "combined" in pred:
        combined = bank_exterior.evaluate(live_banks, pairs, windows, cfg, separate)
        bank_exterior.compare(pred["combined"], combined)
        return dict(pred, pairs=pairs, acoustics=result, combined=combined)
    return dict(pred, pairs=pairs, acoustics=result)


def summary(live):
    if "heat_rejection" not in live:
        return {}
    dx = live["heat_rejection"]
    obs = dx["acoustics"]
    review = {}
    if "combined" in dx:
        v = dx["combined"]
        review["combined_sound"] = dict(
            sources=len(v["sources"]),
            peak_dba=round(v["peak_dba"], 5),
            governing_window=v["critical"],
            limit_dba=v["target_dba"],
            reserve_db=v["reserved_db"],
            source_basis=sorted({c["basis"] for c in v["sources"].values()}),
            field_verified=False,
        )
    return dict(
        heat_rejection=dict(
            **review,
            refrigerant_pairs=len(dx["pairs"]),
            windows=len(obs["windows"]),
            peak_dba=round(obs["peak_dba"], 5),
            governing_window=obs["critical"],
            capacity_confirmed=False,
            site_verified=False,
            scope=dx["scope"],
        )
    )


def detail(dx):
    return {
        k: dict(
            outdoor=v["outdoor"],
            model=v["unit"]["model"],
            valve=v["unit"]["valve"],
            position_m=[round(x, 5) for x in v["xyz"]],
            gas_od_mm=v["unit"]["gas_mm"],
            liquid_od_mm=v["unit"]["liquid_mm"],
            run_m=round(v["inventory"]["external_m"], 5),
            charge_kg=v["inventory"]["study_total_kg"],
            solver_limits_kw_th=v["unit"]["solver_limits_kw_th"],
            taps_m=[
                [round(n, 5) for n in v["lines"][side]["start"]] for side in ("G", "L")
            ],
        )
        for k, v in dx["pairs"].items()
    }


def effects(previous, current):
    old = previous.get("pairs", {})
    new = current.get("pairs", {})
    if old and not new or new and new.keys() != current["units"].keys():
        raise ValueError("Incomplete DX pairs on changed floor")
    return {
        k: (
            "Removed"
            if k not in new
            else "Added"
            if k not in old
            else "Reselected"
            if new[k]["model"] != old[k]["model"] or new[k]["valve"] != old[k]["valve"]
            else "Revised"
            if new[k] != old[k]
            else "Retained"
        )
        for k in sorted(set(old) | set(new))
    }
