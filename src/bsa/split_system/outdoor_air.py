"""Direct balanced outdoor-air pairs for a surveyed floor with ducted splits.

The issued fan duty is shared with the zone model. Pressure and sound are
engineering screens. The untempered air enters the room through its own grille.
"""

from collections import Counter
from copy import deepcopy
from functools import partial
import math

import shapely as sh
from shapely import affinity

from bsa.field import spaces
from bsa.plant import (
    bank_exhaust,
    bank_exhaust_route as route,
    bank_filter,
    service_clearance,
    wenta,
)
from bsa.roomair import room_use

from . import facade, hood_allowance, installation, sound


def parameters(b):
    cfg = b["split"]["balanced_ventilation"]
    positive = {
        "max_pa_m",
        "minimum_weather_spacing_m",
        "minimum_discharge_spacing_m",
        "terminal_spacing_m",
        "opening_head_m",
        "opening_margin_m",
        "clearance_m",
        "kinematic_viscosity",
        "roughness_mm",
        "exit_k",
    }
    if (
        not isinstance(cfg, dict)
        or cfg.keys() - {"hood_tolerance_m"}
        != positive
        | {
            "source",
            "basis",
            "system",
            "velocity_ms",
            "fan_reserve_pa",
            "filter_loading",
        }
        or cfg["basis"] not in ("brief", "assumption")
        or "operating_hours" not in b.get("simulation", {})
        or "room_program" not in b
        or "scope" not in b.get("ifc", {})
        or not all(b["split"].get(k) is True for k in ("all_storeys", "whole_window"))
        or not isinstance(cfg["system"], dict)
        or "transfer_pa" in cfg["system"]
        or not isinstance(cfg["velocity_ms"], dict)
        or cfg["velocity_ms"].keys() != {"weather", "runout"}
    ):
        raise ValueError(
            "Direct ventilation requires a named IFC floor, schedules, window receivers and sourced fan and wall criteria"
        )
    for key in positive:
        wenta.number(cfg[key], key, positive=True)
    for key, value in cfg["velocity_ms"].items():
        wenta.number(value, key, positive=True)
    wenta.number(cfg["fan_reserve_pa"], "fan reserve")
    if "hood_tolerance_m" in cfg:
        wenta.number(cfg["hood_tolerance_m"], "hood tolerance", positive=True)
    for info in (cfg, cfg["system"], cfg["filter_loading"]):
        if (
            not isinstance(info, dict)
            or not isinstance(info.get("source"), str)
            or not info["source"].strip()
            or not info["source"].isprintable()
            or len(info["source"]) > 180
        ):
            raise ValueError("Supply ventilation sources and assumptions")
    air = dict(
        cfg,
        rho=b["loads"]["rho"],
        free_m=b["limits"]["free_m"],
        separate_exhaust=dict(system=dict(cfg["system"], transfer_pa=0)),
    )
    tolerance = air.get("hood_tolerance_m", 0)
    air["minimum_weather_spacing_m"] += 2 * tolerance
    air["minimum_discharge_spacing_m"] += tolerance
    bank_filter.loading(air)
    spec = bank_exhaust.requirements(air, balanced=True)
    if any(f["efficiency"] > 1 or f["size_m"] <= 0 for f in spec["fans"]):
        raise ValueError("Invalid fan efficiency or casing")
    return air, spec


def entries(m, b):
    result = {}
    for r in m["zones"]:
        key = r["key"]
        ref = m["ifc_rooms"][r["id"]]
        gains = room_use.requirements(r, b)
        for code, hood in (("S", "OA"), ("X", "EA")):
            k = "V" + code + key[1:]
            result[k] = dict(
                terminal=k,
                fan="F" + k,
                hood=hood + k,
                code=code,
                guid=ref["guid"],
                room=ref["number"],
                zone=key,
                lps=gains["outdoor_lps"],
                balanced=True,
                fan_pa=gains["fan_pa"],
                efficiency=gains["fan_efficiency"],
            )
    if not result or len(result) != 2 * len(m["zones"]):
        raise ValueError("Invalid room ventilation inventory")
    from . import sanitary

    sanitary.allocate(m, b, result)
    return result


def operating_point(entry, duty, fan):
    """Keep the specified pressure across both fans, including balance loss.

    Loaded pressure includes the same physical balance loss. The annual SQL
    contains the scheduled clean point only.
    """
    if abs(entry["efficiency"] - fan["efficiency"]) > 1e-9:
        raise ValueError("Fan efficiency differs from simulation")
    target = entry["fan_pa"]
    trim = target - duty["required_pa"]
    margin = duty["margin_pa"] - trim
    if trim < -1e-7 or margin < -1e-7:
        raise ValueError("Fan cannot maintain specified pressure and reserve")
    q = entry["lps"] * 0.001
    return dict(
        duty,
        path_pa=duty["required_pa"],
        balance_pa=trim,
        required_pa=target,
        loaded_pa=duty["loaded_pa"] + trim,
        margin_pa=margin,
        clean_w=wenta.power_w(q, target, fan["efficiency"]),
        loaded_w=wenta.power_w(q, duty["loaded_pa"] + trim, fan["efficiency"]),
    )


def occupied(a, b):
    """Reserve the whole rotated indoor footprint, pipe bundle and outdoor access."""
    cfg = b["split"]
    for key, node in {**a["nodes"], **a["services"]["equipment"]}.items():
        x, y, z = node["xyz"]
        w, d, h = node["size"]
        if "diffuser" in node:
            w = d = max(w, node["diffuser"]["module_mm"] / 1000)
        box = sh.box(x - w / 2, y - d / 2, x + w / 2, y + d / 2)
        shape = affinity.rotate(box, node["angle"], origin=(x, y), use_radians=True)
        yield key, shape, -math.inf, math.inf
        if node["kind"] == "outdoor":
            slot = a["service_routes"]["Z" + key[1:]]["slot"]
            back = slot.get("setback_m", cfg["back_from_inner_face_m"])
            access = facade.reservation(dict(slot, setback_m=back), node["size"], cfg)
            yield key, access, -math.inf, math.inf
            yield key, facade.sleeve(slot), -math.inf, math.inf
    for key, d in {**a["ducts"], **a["services"]["pipes"]}.items():
        edge = sh.LineString([d["start"][:2], d["end"][:2]])
        yield key, edge.buffer((d.get("mm") or d["od_mm"]) / 2000), -math.inf, math.inf


def point(circuit, kind):
    return circuit["network"]["nodes"][circuit["entry"][kind]]["xyz"]


def sources(a):
    from .performance import DATA

    return {
        k: dict(
            xyz=n["xyz"],
            cooling_lwa=DATA["devices"][
                a["nodes"]["U" + k[1:]]["selection"].split(" / ")[0]
            ]["cooling_lwa"],
        )
        for k, n in a["services"]["equipment"].items()
        if n["kind"] == "outdoor"
    }


def acoustic(outdoor, windows, cfg, circuits):
    items = outdoor.copy()
    for circuit in circuits.values():
        for kind in ("fan", "hood"):
            name = circuit["entry"][kind]
            items[name] = dict(
                xyz=point(circuit, kind), cooling_lwa=circuit["duty"][kind + "_lwa"]
            )
    result = sound.review(items, windows, cfg)
    if result["status"] != "pass":
        raise ValueError("Combined ventilation noise or receiver distance")
    tolerance = cfg.get("balanced_ventilation", {}).get("hood_tolerance_m")
    if tolerance:
        result["hood_allowance"] = hood_allowance.assess(
            result, items, circuits, cfg, tolerance
        )
    result.update(
        source_count=len(items),
        scope="All condensers at nominal cooling plus all ventilation fans and hoods including WC exhaust. All surveyed storeys. Check ambient levels, directivity and reflections."
        if any(c["entry"].get("sanitary") for c in circuits.values())
        else "All condensers at nominal cooling plus both fans and hoods in each room. All surveyed storeys. Check ambient levels, directivity and reflections.",
    )
    return result


def separate(a, b, air):
    if (
        math.dist(point(a, "terminal")[:2], point(b, "terminal")[:2])
        < air["terminal_spacing_m"]
    ):
        return False
    if (
        a["entry"]["code"] != b["entry"]["code"]
        and math.dist(point(a, "hood")[:2], point(b, "hood")[:2])
        < air["minimum_weather_spacing_m"]
    ):
        return False
    return True


def duty_and_clearance(c, fans, air, nearest, cfg):
    entry = c["entry"]
    c["duty"] = operating_point(entry, c["duty"], fans[c["duty"]["fan"]])
    tolerance = air.get("hood_tolerance_m", 0)
    if tolerance:
        hood_allowance.spool(c, tolerance)
        loc = point(c, "hood")
        if (
            min(math.dist(loc, p) for p in nearest(loc))
            < cfg["far_field_m"] + tolerance - 1e-8
        ):
            raise ValueError("Hood set-out reaches the acoustic near field")


def search(options, air, finish):
    """Search mutually compatible reserved solids. Stop explicitly at the evaluation limit."""
    order = sorted(options, key=lambda key: (len(options[key]), key))
    rejected = Counter()
    attempts = 0
    nodes = 0

    def choose(i, taken, parts, available):
        nonlocal attempts, nodes
        if i == len(order):
            attempts += 1
            try:
                return finish(dict(sorted(taken.items())))
            except ValueError as err:
                rejected[str(err)] += 1
                return
        k = order[i]
        for c, shapes in available[k]:
            nodes += 1
            if nodes > 50000 or attempts >= 256:
                raise ValueError(
                    f"Direct ventilation search limit at {k} after {attempts} complete options / {rejected.most_common(3)}"
                )
            if not all(separate(c, q, air) for q in taken.values()):
                rejected[k + " separation"] += 1
                continue
            if service_clearance.blocked(
                [s[1:] for s in shapes], parts, air["clearance_m"], None
            ):
                rejected[k + " clash"] += 1
                continue
            remaining = available
            if forward:
                remaining = {}
                for other in order[i + 1 :]:
                    remaining[other] = [
                        pair for pair in available[other] if separate(c, pair[0], air)
                    ]
                    if not remaining[other]:
                        rejected[k + " prevents " + other] += 1
                        break
                if any(not group for group in remaining.values()):
                    continue
            found = choose(i + 1, {**taken, k: c}, [*parts, *shapes], remaining)
            if found:
                return found

    forward = any(
        c.get("entry", {}).get("sanitary")
        for group in options.values()
        for c, _ in group
    )
    result = choose(0, {}, [], options)
    if not result:
        raise ValueError(
            f"No coordinated direct ventilation layout / {rejected.most_common(4)}"
        )
    return dict(result, attempts=attempts, examined=nodes, conflicts=dict(rejected))


def opening(cut):
    x, y, z = cut["centre_m"]
    half = cut["opening_m"] / 2
    # Carry the cutter 1 mm past each wall face. At a coincident face the
    # rounded IFC origin can otherwise leave a zero-thickness return in Revit.
    # The clear width, height and surveyed wall depth remain unchanged.
    t = cut["depth_m"] / 2 + 0.001
    w, d = (half, t) if cut["axis"] else (t, half)
    return z - half, z + half, sh.box(x - w, y - d, x + w, y + d)


class NoPair(ValueError):
    """A physical space cannot accept both outdoor paths in this layout."""

    def __init__(self, zone, message):
        self.zone = zone
        super().__init__(message)


class ReservedSpace:
    """Filter plan candidates by bounds, keeping the exact three-dimensional test."""

    def __init__(self, parts):
        self.parts = list(parts)
        self.index = sh.STRtree([p for _, p, _, _ in self.parts])

    def conflict(self, shapes, gap):
        parts = [s[1:] for s in shapes]
        indices = self.index.query(
            [p for p, _, _ in parts], predicate="dwithin", distance=gap
        )[1]
        if not len(indices):
            return None
        # Keep the original reservation order for reproducible diagnostics.
        others = [self.parts[i] for i in sorted(set(indices))]
        return service_clearance.blocked(parts, others, gap, None)


def design(m, b, a, *, prior=None):
    targets = b.get("_ventilation_pa")
    if targets:
        b = {k: v for k, v in b.items() if k != "_ventilation_pa"}
    # Keep previously feasible wall cuts. Expand only a blocked room and
    # always recheck all rooms together under the original constraints.
    refined = set()
    while True:
        try:
            result = place(m, b, a, refined)
            if prior:
                from . import outdoor_retention

                if outdoor_retention.changes(prior, result["circuits"]):
                    refined = {z["key"] for z in m["zones"]}
                    result = place(m, b, a, refined, revisit=(prior, result))
            if refined:
                result["refined_wall_bands"] = sorted(refined)
            if targets:
                from . import ventilation_pressure

                return ventilation_pressure.reprice(result, b, targets)
            return result
        except NoPair as exc:
            if exc.zone in refined:
                raise
            refined.add(exc.zone)


def variants(m, entry, scene, air, spec, index, lookup, *, refine):
    from . import sanitary_route

    solve = (
        partial(sanitary_route.variants, study=m["sanitary"])
        if entry.get("sanitary")
        else route.variants
    )
    return solve(entry, m["ifc_scope"], scene, air, spec, index, lookup, refine=refine)


def place(m, b, a, refined, *, revisit=None):
    air, spec = parameters(b)
    cfg = b["split"]
    scope = m["ifc_scope"]
    floor = {r["floor"] for r in m["zones"]}
    if len(floor) != 1 or len(a["levels"]) != 1:
        raise ValueError("Select one storey for direct ventilation")
    by = spaces.parse(m)
    level = next(iter(floor))
    windows = sound.survey_windows(by, level, cfg)
    if not windows:
        raise ValueError("Direct ventilation requires window receptors")
    nearest = sound.receiver_field(windows, cfg)
    scene = by[level]
    index = sh.STRtree([s["p"] for s in scene])
    lookup = {s["guid"]: s for s in scene}
    plant = sources(a)
    space = ReservedSpace(occupied(a, b))
    if "sanitary" in m:
        reserved = []
        for rec in m["sanitary"]["pairs"].values():
            transfer = rec["transfer"]
            z0, z1, part = opening(transfer)
            shape = (transfer["duct"], part, z0, z1)
            if space.conflict([shape], air["clearance_m"]) or ReservedSpace(
                reserved
            ).conflict([shape], air["clearance_m"]):
                raise ValueError("Blocked sanitary transfer " + transfer["duct"])
            reserved.append(shape)
        space = ReservedSpace([*space.parts, *reserved])
    fans = {x["id"]: x for x in spec["fans"]}
    choices = {}
    inventory = {}
    for key, entry in entries(m, b).items():
        if (
            lookup.get(entry["guid"], {}).get("id")
            != scope["rooms"][entry["guid"]]["id"]
        ):
            raise ValueError("Missing parent space for " + key)
        try:
            options = variants(
                m,
                entry,
                scene,
                air,
                spec,
                index,
                lookup,
                refine=entry["zone"] in refined,
            )
        except route.NoWallPath as exc:
            if entry["zone"] in refined:
                raise
            raise NoPair(entry["zone"], str(exc)) from exc
        eligible = []
        rejects = Counter()
        for c, parts in options:
            try:
                duty_and_clearance(c, fans, air, nearest, cfg)
            except ValueError as exc:
                rejects[str(exc)] += 1
                continue
            if entry["code"] == "S" and any(
                math.dist(point(c, "hood")[:2], n["xyz"][:2])
                < air["minimum_discharge_spacing_m"]
                for n in plant.values()
            ):
                rejects["Condenser proximity"] += 1
                continue
            if any(
                n["kind"] == "terminal"
                and math.dist(point(c, "terminal")[:2], n["xyz"][:2])
                < air["terminal_spacing_m"]
                for n in a["nodes"].values()
            ):
                rejects["Recirculation grille spacing"] += 1
                continue
            if any(
                min(math.dist(loc, p) for p in nearest(loc)) < cfg["far_field_m"]
                for loc in (point(c, "fan"), point(c, "hood"))
            ):
                rejects["Near-field receiver"] += 1
                continue
            z0, z1, cut = opening(c["cut"])
            parts = parts + [(key, cut, z0, z1)]
            if "partition" in c:
                z0, z1, cut = opening(c["partition"])
                parts.append((c["partition"]["probe"], cut, z0, z1))
            hit = space.conflict(parts, air["clearance_m"])
            if hit:
                rejects["Occupied by " + hit] += 1
                continue
            eligible.append((c, parts))
        if not eligible:
            raise NoPair(
                entry["zone"],
                f"Direct ventilation held at {key} / {rejects.most_common(4)}",
            )
        choices[key] = eligible
        inventory[key] = dict(
            candidates=len(options), eligible=len(eligible), rejected=dict(rejects)
        )

        if entry["code"] == "X" and not entry.get("sanitary"):
            supply = choices["VS" + entry["zone"][1:]]
            if not any(
                separate(s, x, air)
                and not service_clearance.blocked(
                    [v[1:] for v in xs], ss, air["clearance_m"], None
                )
                for s, ss in supply
                for x, xs in eligible
            ):
                raise NoPair(
                    entry["zone"], "No separated ventilation pair for " + entry["zone"]
                )

    def finish(circuits):
        return dict(circuits=circuits, noise=acoustic(plant, windows, cfg, circuits))

    if revisit:
        from . import outdoor_retention

        prior, initial = revisit
        result = outdoor_retention.solve(
            choices, prior, initial, air, plant, nearest, cfg, finish
        )
        result.update({k: initial[k] for k in ("attempts", "examined", "conflicts")})
    else:
        result = search(choices, air, finish)
    return dict(
        result,
        **({"sanitary": m["sanitary"]} if "sanitary" in m else {}),
        inventory=inventory,
        source=air["source"],
        basis=air["basis"],
        field_verified=False,
        construction_approved=False,
    )


def plan(m, b, regions, rows, routes, *, prior=None):
    from bsa.roomair import native, survey

    a = native.system(m, survey.prepare(m, b), rows, b, service_rooms=regions)
    installation.compile_job(a, regions, rows, routes, b)
    return design(m, b, a, prior=prior)


def openings(c):
    yield c["cut"]
    if "partition" in c:
        yield c["partition"]
    if c["entry"].get("sanitary"):
        yield c["entry"]["transfer"]


def install(m, b, a, proposal):
    from . import outdoor_retention

    selected = design(m, b, a, prior=outdoor_retention.history(proposal))
    if selected != proposal.get("balanced_ventilation"):
        raise ValueError("Stale direct ventilation selection")
    a["balanced_ventilation"] = selected
    cuts = []
    for record in selected["circuits"].values():
        cuts.extend(dict(cut, height_m=cut["opening_m"]) for cut in openings(record))
        for field in ("nodes", "ducts"):
            extra = record["network"][field]
            if a[field].keys() & extra.keys():
                raise ValueError("Duplicate direct ventilation mark")
            a[field].update(extra)
    level = a["levels"][0]
    level["air_openings"] = cuts
    installation.cut_clearances(level, [opening(cut) for cut in cuts])


def verify_cuts(cuts, measured):
    if {c.get("probe", c["duct"]) for c in cuts} != measured.keys() or len(cuts) != len(
        measured
    ):
        raise ValueError("Missing or repeated ventilation penetration")
    for c in cuts:
        w, d = c["opening_m"], c["depth_m"]
        expected = [w, w, 0, d, d, d, d, 0, 0, 0, 0]
        r = measured[c.get("probe", c["duct"])]
        if len(r) != 11 or not math.dist(r, expected) < 0.0002:
            raise ValueError("Ventilation opening probes " + c["duct"])


def replay(m, b, a, receipt):
    from bsa.plant import pressure

    air, spec = parameters(b)
    fans = {f["id"]: f for f in spec["fans"]}
    verify_cuts(
        a["levels"][0]["air_openings"], receipt["survey"].get("air_openings", {})
    )
    expected = entries(m, b)
    installed = deepcopy(a["balanced_ventilation"]["circuits"])
    if installed.keys() != expected.keys():
        raise ValueError("Incomplete direct ventilation")
    items = receipt["items"]
    for k, c in installed.items():
        e = c["entry"]
        if e != expected[k] or abs(items[k]["airflow"] / 3.6 - e["lps"]) > 0.001:
            raise ValueError("Direct ventilation flow " + k)
        net = c["network"]
        for tag, node in net["nodes"].items():
            node["xyz"] = items[tag]["xyz"]
        for name, d in net["ducts"].items():
            live = items[name]
            net["ducts"][name] = pressure.resized(
                dict(d, q=live["q"], m=live["m"]), live["mm"], air
            )
        fan = fans[items[e["fan"]]["selection"]]
        actual = dict(e, lps=items[k]["airflow"] / 3.6)
        duty = operating_point(
            actual, bank_exhaust.evaluate(actual, net, air, fan), fan
        )
        if any(
            abs(duty[f] - c["duty"][f]) > 0.025
            for f in (
                "path_pa",
                "balance_pa",
                "loaded_pa",
                "margin_pa",
                "clean_w",
                "loaded_w",
            )
        ):
            raise ValueError("Direct ventilation duty " + k)
        c.update(duty=duty, read_lps=actual["lps"])
    units = sources(a)
    for name, v in units.items():
        v["xyz"] = receipt["services"]["items"][name]["xyz"]
    windows = sound.survey_windows(spaces.parse(m), m["zones"][0]["floor"], b["split"])
    total = acoustic(units, windows, b["split"], installed)
    if (
        abs(
            hood_allowance.governing(total)["worst_dba"]
            - hood_allowance.governing(a["balanced_ventilation"]["noise"])["worst_dba"]
        )
        > 0.005
    ):
        raise ValueError("Set-out sound changed after reopening")
    if (
        abs(total["worst_dba"] - a["balanced_ventilation"]["noise"]["worst_dba"])
        > 0.005
    ):
        raise ValueError("Combined sound changed after reopening")

    def distance(x, y, kind):
        return math.dist(point(x, kind)[:2], point(y, kind)[:2])

    supply = [c for c in installed.values() if c["entry"]["code"] == "S"]
    exhaust = [c for c in installed.values() if c["entry"]["code"] == "X"]
    spacing = min(distance(x, y, "hood") for x in supply for y in exhaust)
    discharge = min(
        math.dist(point(x, "hood")[:2], y["xyz"][:2])
        for x in supply
        for y in units.values()
    )
    if (
        spacing < air["minimum_weather_spacing_m"] - 1e-5
        or discharge < air["minimum_discharge_spacing_m"] - 1e-5
    ):
        raise ValueError("Reopened outdoor air separation")
    return dict(
        circuits=installed,
        **(dict(sanitary=m["sanitary"]) if "sanitary" in m else {}),
        noise=total,
        hood_spacing_m=spacing,
        discharge_spacing_m=discharge,
        outdoor_lps=math.fsum(c["read_lps"] for c in supply),
        exhaust_lps=math.fsum(c["read_lps"] for c in exhaust),
        clean_w=math.fsum(c["duty"]["clean_w"] for c in installed.values()),
        loaded_w=math.fsum(c["duty"]["loaded_w"] for c in installed.values()),
        least_margin_pa=min(c["duty"]["margin_pa"] for c in installed.values()),
        field_verified=False,
        construction_approved=False,
    )


def annual(vent, data):
    duty = data["base"]
    hours = duty["operation"]["available_h"]
    rooms = duty["zones"]
    if {c["entry"]["zone"] for c in vent["circuits"].values()} != rooms.keys():
        raise ValueError("Ventilation and annual zone inventories differ")
    for k, z in rooms.items():
        p = z["program"]
        runs = [c for c in vent["circuits"].values() if c["entry"]["zone"] == k]
        normal = [c for c in runs if not c["entry"].get("sanitary")]
        if len(normal) != 2 or {c["entry"]["code"] for c in normal} != {"S", "X"}:
            raise ValueError("Missing direct ventilation pair " + k)
        for side in ("S", "X"):
            paths = [c for c in runs if c["entry"]["code"] == side]
            if (
                abs(math.fsum(c["read_lps"] for c in paths) - p["min_on_lps"]) > 0.001
                or abs(math.fsum(c["duty"]["clean_w"] for c in paths) - p["fan_each_w"])
                > 0.001
            ):
                raise ValueError("Simulated outdoor flow or fan demand " + k)
        if not math.isclose(
            p["vent_fans_kwh"],
            sum(c["duty"]["clean_w"] for c in runs) * hours / 1000,
            abs_tol=0.005,
        ):
            raise ValueError("Ventilation meter reconciliation " + k)
    from . import sanitary

    check = sanitary.balance(vent)
    return dict(
        pairs=len(rooms),
        **(dict(sanitary=check) if check else {}),
        operating_h=hours,
        ventilation_kwh=math.fsum(
            z["program"]["vent_fans_kwh"] for z in rooms.values()
        ),
        peak_dba=vent["noise"]["worst_dba"],
        **hood_allowance.summary(vent["noise"]),
        field_verified=False,
    )


def wall_parts(objects, cuts):
    """Remove only the measured clear spans from their identified host walls."""
    for obj in objects:
        openings = [
            opening(c)
            for c in cuts
            if obj["kind"] == "WALL"
            and c["wall"] == obj["id"]
            and c["guid"] == obj.get("guid")
        ]
        if not openings:
            yield obj
            continue
        start = obj["z"]
        end = start + obj["h"]
        heights = sorted(
            {
                start,
                end,
                *(
                    h
                    for bottom, top, _ in openings
                    for h in (bottom, top)
                    if start < h < end
                ),
            }
        )
        for low, high in zip(heights, heights[1:]):
            middle = (low + high) / 2
            solid = obj["p"]
            for z0, z1, cut in openings:
                if z0 < middle < z1:
                    solid = solid.difference(cut)
            for part in sh.get_parts(solid):
                if part.area > 1e-9:
                    yield dict(obj, p=part, z=low, h=high - low)
