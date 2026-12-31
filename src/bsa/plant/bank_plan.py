"""Generate shared supply and extract options from an already scoped floor."""

from collections import Counter
from functools import lru_cache
import re

from bsa.field import spaces
from . import bank_branches, bank_equivalence, bank_graph, wenta
from .bank_routes import coordinate, coordinated_services, rank


class NoServiceRoute(ValueError):
    """No common peak solution for the available handlers on this band."""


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


def plan(model, b, hashes, *, heaters=frozenset(), flow_floors=None, zoning=None):
    air = bank_branches.conditions(b)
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
        return bank_branches.layout(
            rooms[key],
            air,
            b,
            temp,
            floor_lps=max(minimum, flow_floors.get(key, 0)),
            screen=screens[key],
        )

    groups = []
    options = []
    for i, band in enumerate(bank_branches.groups(rooms.values())):
        variants = []
        held = []
        for parts in bank_branches.partitions(band):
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
    bank_equivalence.check(model, chosen)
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
