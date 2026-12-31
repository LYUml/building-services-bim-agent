"""Default shared supply and extract design for a named, aligned IFC office floor."""

from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import re

from bsa import workspace
from bsa.field import spaces
from bsa.split_system.ifc_survey import survey
from . import bank_graph, bank_rooms, system_choice, wenta
from bsa.issue_files import digest, save


class NoServiceRoute(ValueError):
    """No common peak solution for the available handlers on this band."""


def inputs(model, brief, out):
    d = Path(out).resolve()
    if not workspace.intake_output(d) or d.exists():
        raise ValueError("Use a new project output")
    return (*load_source(model, brief), d)


def load_source(model, brief):
    files = [Path(p).resolve() for p in (model, brief)]
    if not all(workspace.allowed(p) for p in files):
        raise ValueError("Select project inputs")
    hashes = list(map(digest, files))
    b = json.loads(files[1].read_text(encoding="utf-8-sig"))
    data = survey(files[0], hashes[0])
    if hashes != list(map(digest, files)):
        raise ValueError("Changed building or brief")
    data["brief_sha256"] = hashes[1]
    original = b
    split_screen = None
    if "shared_alternative" in b:
        b, split_screen = system_choice.alternative(data, original)
    m, level = bank_rooms.intake(data, b)
    if split_screen:
        system_choice.bind(m["ifc_scope"], split_screen, original)
    if "separate_exhaust" in b["shared_air"]:
        from bsa.split_system import ifc_exhaust

        ifc_exhaust.bind(
            files[0], data, m["ifc_scope"], b["shared_air"]["separate_exhaust"]
        )
        if hashes != list(map(digest, files)):
            raise ValueError("Changed exhaust survey or brief")
    return m, level, b, hashes


def validate_products(air):
    from . import bank_filter

    bank_filter.loading(air)
    units = air["units"]
    if not units or len({u["id"] for u in units}) != len(units):
        raise ValueError("Provide unique AHU targets or selections")
    for u in units:
        if (
            not re.fullmatch(r"[a-zA-Z0-9._-]{1,20}", u["id"])
            or u["basis"] not in ("brief", "assumption", "catalogue")
            or not u["source"].strip()
            or len(u["cabinet_m"]) != 3
        ):
            raise ValueError("Identify AHU capacity, source and basis")
        for k in ("limits_m3h", "cooling_kw", "heat_kw", "ua_w_k"):
            wenta.number(u[k], k, positive=True)
        for x in u["cabinet_m"]:
            wenta.number(x, "cabinet size", positive=True)
        if min(u["cabinet_m"]) < 0.7:
            raise ValueError("AHU clearance")
    for k in ("outside_setback_m", "hood_offset_m"):
        wenta.number(air[k], k, positive=True)


def balance(rooms, temp, air, select):
    """Raise flows only where required to overlap the winter temperature intervals."""
    rows = {r["key"]: select(r["key"], temp, 0) for r in rooms}
    changes = []
    tolerance = air["peak_tolerance_k"]
    for _ in range(1 + len(rows) * 4):
        needs = {k: r["heating_supply_c"] for k, r in rows.items()}
        maximum = min(needs.values()) + 2 * tolerance
        worst = max(needs, key=needs.get)
        if needs[worst] <= maximum + 1e-8:
            return rows, changes
        r = rows[worst]
        new = r["flow_lps"] * (needs[worst] - air["heat_c"]) / (maximum - air["heat_c"])
        revised = select(worst, temp, new)
        if revised["flow_lps"] <= r["flow_lps"]:
            raise ValueError("No winter control improvement " + worst)
        changes.append(
            dict(
                key=worst,
                reason="shared winter supply",
                before_lps=r["flow_lps"],
                after_lps=revised["flow_lps"],
                before_c=needs[worst],
                after_c=revised["heating_supply_c"],
            )
        )
        rows[worst] = revised
    raise ValueError("No common winter control range")


def controls(rows, b, air, *, assisted=frozenset()):
    """Recompute CAV supply resets at estimated peaks and at the sizing margin."""
    results = {}
    for label, margin in (("design", b["loads"]["margin"]), ("peak", 1.0)):
        cold = {}
        hot = {}
        for key, r in rows.items():
            c = air["rho"] * air["cp"] * r["flow_lps"] * 0.001
            cold[key] = air["cool_c"] - margin * r["duty"]["sensible_w"] / c
            hot[key] = air["heat_c"] + margin * r["duty"]["heating_w"] / c

        def point(request, target):
            common = (min(request.values()) + max(request.values())) / 2
            deviation = max(abs(t - common) for t in request.values())
            if deviation > air["peak_tolerance_k"] + 1e-7:
                raise ValueError("Outside common supply range")
            return dict(
                supply_c=common,
                deviation_k=deviation,
                room_c={k: target + common - t for k, t in request.items()},
            )

        if assisted:
            from .bank_zoning import heat_balance

            heating = heat_balance(hot, rows, assisted, air)
        else:
            heating = point(hot, air["heat_c"])
        results[label] = dict(cooling=point(cold, air["cool_c"]), heating=heating)
    return results


def choose_bank(
    tag, rooms, sign, air, b, select, scene, *, heaters=frozenset(), assist=False
):
    from .bank_space import coordinate_height, penetrations

    trials = []
    rejects = Counter()
    for temp in sorted(set(air["design_supply_c"])):
        try:
            if assist:
                rows = {r["key"]: select(r["key"], temp, 0) for r in rooms}
                changes = []
                reset = controls(rows, b, air, assisted=heaters.intersection(rows))
            else:
                rows, changes = balance(rooms, temp, air, select)
                reset = controls(rows, b, air)
        except ValueError as err:
            rejects[str(err)] += 1
            continue
        heat = max(r["heating_supply_c"] for r in rows.values())
        for unit in air["units"]:
            try:
                if (
                    sum(r["flow_lps"] for r in rows.values()) * 3.6
                    > unit["limits_m3h"] + 1e-7
                ):
                    raise ValueError("Volume range")
                net = bank_graph.topology(tag, rooms, sign, rows, air, unit)
                if targets := heaters.intersection(rows):
                    from .bank_trim import install

                    install(net, air["electric_trim"], rows, targets, air)
                result = bank_graph.performance(net, air, unit, temp, heat, select=True)
                fitted, heights = coordinate_height(net, rooms, rows, air)
                cuts = penetrations(net, rooms, scene, air)
            except ValueError as err:
                rejects[str(err)] += 1
                continue
            plant = result["plant"]
            metrics = dict(
                q=plant["q"],
                cooling=plant["cooling_coil_kw"],
                fan_w=sum(plant["fan_electric_kw"]) * 1000,
                area=result["surface_m2"],
                length=result["length_m"],
                equipment=unit["limits_m3h"],
            )
            trials.append(
                dict(
                    tag=tag,
                    sign=sign,
                    unit=unit["id"],
                    supply_c=temp,
                    heat_supply_c=heat,
                    rooms=fitted,
                    heights=heights,
                    controls=reset,
                    metrics=metrics,
                    airflow_changes=changes,
                    network=net,
                    performance=result,
                    cuts=cuts,
                )
            )
    if not trials:
        raise ValueError(tag + " / " + " | ".join(sorted(rejects)[:5]))
    chosen = min(trials, key=lambda t: rank([t]))
    chosen["alternatives"] = [
        dict(**v["metrics"], unit=v["unit"], supply_c=v["supply_c"]) for v in trials
    ]
    chosen["rejected"] = dict(rejects)
    return chosen


def rank(banks):
    # Require all project limits first. Minimise outdoor volume, then installed
    # envelope, design fan input and duct area. Do not equate these with annual cost.
    return tuple(
        round(sum(bank["metrics"][k] for bank in banks), 5)
        for k in ("q", "equipment", "fan_w", "area", "length")
    )


def coordinate(groups, air, *, check_services=None):
    """Retry feasible whole networks when local choices conflict across the floor."""
    from .service_clearance import check_spacing
    from .interference import planned

    def verify(banks):
        check_spacing(banks, air)
        planned({k: d for b in banks for k, d in b["network"]["ducts"].items()}, {})
        if check_services is not None:
            check_services(banks)

    ordered = [sorted(group, key=rank) for group in groups]
    baseline = [v[0] for v in ordered]
    try:
        verify([b for selected in baseline for b in selected])
    except ValueError as exc:
        first = str(exc)
    else:
        return baseline, None

    # Check each prefix before extending it. A collision between two fixed
    # networks cannot be fixed by adding an unrelated third network.
    rejects = Counter()

    def search(i, prefix):
        if i == len(ordered):
            return []
        for candidate in ordered[i]:
            current = prefix + candidate
            try:
                verify(current)
            except ValueError as exc:
                rejects[str(exc)] += 1
                continue
            rest = search(i + 1, current)
            if rest is not None:
                return [candidate, *rest]
        return None

    result = search(0, [])
    if result is None:
        raise ValueError(f"{first}. No compatible floor grouping among retained routes")

    def describe(parts):
        return [
            [
                dict(rooms=list(b["rooms"]), unit=b["unit"], sign=b["sign"])
                for b in group
            ]
            for group in parts
        ]

    return result, dict(
        cause=first,
        before=describe(baseline),
        after=describe(result),
        before_metrics=rank([b for group in baseline for b in group]),
        rejected=dict(rejects),
        policy="First compatible combination of retained groupings in local rank order",
    )


def coordinated_services(model, b, scene, air, *, route_choices=None):
    """Use the same service and access checks for layout and resizing."""
    services = None
    if "condensate" in air or "heat_rejection" in air or "separate_exhaust" in air:
        from . import bank_dx, bank_exhaust_route, gravity_branch

        obstacles = gravity_branch.architecture(model)
        site = bank_dx.site(model, air) if "heat_rejection" in air else None
        separate = (
            (
                route_choices
                if route_choices is not None
                else bank_exhaust_route.prepare(model, scene, air)
            )
            if "separate_exhaust" in air
            else None
        )

        def services(candidate):
            if separate:

                def finish(supplement, additional):
                    blocked = [*obstacles, *additional]
                    if site:
                        return bank_dx.routes(
                            candidate, b, blocked, site, separate=supplement
                        )
                    if "condensate" in air:
                        return dict(condensate=gravity_branch.routes(candidate, b, blocked))
                    return {}

                return bank_exhaust_route.arrange(
                    separate,
                    candidate,
                    model["ifc_scope"]["separate_exhaust"],
                    air,
                    finish,
                )
            if site:
                return bank_dx.routes(candidate, b, obstacles, site)
            return dict(condensate=gravity_branch.routes(candidate, b, obstacles))

    return services


def plan(model, b, hashes, *, heaters=frozenset(), flow_floors=None, zoning=None):
    air = bank_rooms.conditions(b)
    validate_products(air)
    if ("separate_exhaust" in air) != ("separate_exhaust" in model["ifc_scope"]):
        raise ValueError("Separate exhaust scope mismatch")
    rooms = {r["key"]: r for r in model["zones"]}
    flow_floors = flow_floors or {}
    if not (set(heaters) | set(flow_floors)) <= set(rooms):
        raise ValueError("Unknown revised room")
    if zoning and (
        set(zoning["owners"]) != set(rooms) or not set(zoning["assist"]) <= heaters
    ):
        raise ValueError("Incomplete branch assignment")
    scene = spaces.parse(model)[model["zones"][0]["floor"]]
    from .bank_columns import screen

    screens = {k: screen(room, scene, air) for k, room in rooms.items()}

    @lru_cache(maxsize=512)
    def select(key, temp, minimum):
        return bank_rooms.layout(
            rooms[key],
            air,
            b,
            temp,
            floor_lps=max(minimum, flow_floors.get(key, 0)),
            screen=screens[key],
        )

    groups = []
    options = []
    for i, band in enumerate(bank_rooms.groups(rooms.values())):
        variants = []
        held = []
        for parts in bank_rooms.partitions(band):
            tagged = [
                ("%02d%s" % (i + 1, "W" if sign == 1 else "E"), sign, group)
                for sign, group in parts
            ]
            if zoning and any(
                zoning["owners"][r["key"]] != "AH" + tag
                for tag, _, group in tagged
                for r in group
            ):
                continue
            try:
                banks = [
                    choose_bank(
                        tag,
                        group,
                        sign,
                        air,
                        b,
                        select,
                        scene,
                        heaters=heaters,
                        assist=bool(
                            zoning and any(r["key"] in zoning["assist"] for r in group)
                        ),
                    )
                    for tag, sign, group in tagged
                ]
            except ValueError as exc:
                held.append(str(exc))
                continue
            variants.append(banks)
        if not variants:
            raise NoServiceRoute(
                "No supported service route for "
                + ", ".join(r["key"] for r in band)
                + " / "
                + (" / ".join(sorted(set(held))[:3]) or "no exterior end")
            )
        groups.append(variants)
        options.append(
            dict(
                alternatives=[
                    dict(groups=[list(v["rooms"]) for v in banks], metrics=rank(banks))
                    for banks in variants
                ],
                held=held,
            )
        )
    services = coordinated_services(model, b, scene, air)
    selected, correction = coordinate(groups, air, check_services=services)
    for record, best in zip(options, selected, strict=True):
        record["selected"] = [list(v["rooms"]) for v in best]
    chosen = [bank for part in selected for bank in part]
    if Counter(k for t in chosen for k in t["rooms"]) != Counter(rooms.keys()):
        raise ValueError("Incomplete shared-air coverage")
    system_choice.check(model, chosen)
    support = services(chosen) if services else {}
    if "separate_exhaust" in support:
        # Allocate floor fan electricity to exactly one simulation domain.
        chosen[0]["separate_fan_w"] = support["separate_exhaust"]["clean_w"]
    return dict(
        schema="bsa.shared-air/1",
        input_sha256=hashes,
        building=model["building"],
        scope=model["ifc_scope"],
        banks=chosen,
        groups=options,
        metrics_order=["m3h", "installed_m3h", "fan_w", "barrel_m2", "length_m"],
        metrics=rank(chosen),
        construction_approved=False,
        measured_airflow=False,
        **support,
        **({"route_correction": correction} if correction else {}),
    )


def run(model, brief, out, *, weather=None):
    m, level, b, hashes, d = inputs(model, brief, out)
    result = plan(m, b, hashes)
    details = {}
    if "simulation" in b or weather is not None:
        from . import bank_feedback

        study = d.with_name(d.name + ".study")
        if not workspace.intake_output(study):
            raise ValueError("Use a new project comparison folder")
        exe = bank_feedback.prepare(b, weather)
        result, record = bank_feedback.compare(
            m, b, hashes, result, study, weather, exe
        )
        if result is None:
            return bank_feedback.hold(study)
        if list(map(digest, (model, brief))) != hashes:
            raise ValueError("Shared air inputs changed")
        details = dict(
            comparison=str(study / "comparison.json"), selected=record["selected"]
        )
    d.parent.mkdir(exist_ok=True, parents=True)
    save(d, result)
    from . import bank_exhaust

    return dict(
        plan=str(d),
        **system_choice.summary(m),
        **bank_exhaust.summary(result),
        **details,
        zones=len(m["zones"]),
        flow_m3h=result["metrics"][0],
        units=len(result["banks"]),
        outlets=sum(
            r["count"] for bank in result["banks"] for r in bank["rooms"].values()
        ),
        construction_approved=False,
    )
