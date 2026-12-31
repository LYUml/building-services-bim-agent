"""Recover an eligible prior layout and reselect every branch for the new load."""

from copy import deepcopy

from . import bank_plan, bank_season, bank_snapshot


def initial_plan(model, b, hashes, basis):
    """Retry a failed common reset from identified prior branches, without raising fan limits."""
    from bsa.roomair import thermal_loads
    from . import bank_zoning

    try:
        return bank_plan.plan(model, b, hashes)
    except bank_plan.NoServiceRoute as failure:
        if not basis or "electric_trim" not in b["shared_air"]:
            raise
        previous = basis["previous"]
        rooms = {}
        for room in model["zones"]:
            guid = model["ifc_rooms"][room["id"]]["guid"]
            if not guid or guid in rooms:
                raise ValueError("Missing or duplicate prior room identity")
            duty = thermal_loads.duty(room, b, central_outdoor=True)
            rooms[guid] = dict(
                key=room["key"],
                requirements=bank_snapshot.requirements(
                    duty, duty["program"]["outdoor_lps"]
                ),
            )
        zoning = bank_zoning.assignment(previous, dict(rooms=rooms))
        if not zoning:
            raise
        try:
            plan = restore(model, b, hashes, previous, zoning=zoning)
        except ValueError as err:
            raise bank_plan.NoServiceRoute(
                f"{failure}. Prior groups with branch heat also failed / {err}"
            ) from err
        plan["route_recovery"] = dict(
            rejected=str(failure),
            zoning=zoning,
            previous_issue_sha256=basis["previous_issue_sha256"],
        )
        return plan


def restore(model, b, hashes, baseline, *, zoning=None, increase=None):
    """Use the prior supply as a lower bound. Size all equipment and branches again."""
    old = baseline["rooms"]
    keys = {model["ifc_rooms"][r["id"]]["guid"]: r["key"] for r in model["zones"]}
    if keys.keys() != old.keys():
        raise ValueError("Different space identities in prior shared layout")
    flows = {keys[g]: r["supply_lps"] for g, r in old.items()}
    for k, target in (increase or {}).items():
        flows[k] = max(flows[k], target)
    settings = {keys[g]: r["control"] for g, r in old.items()}
    heaters = {k for k, v in settings.items() if v["trim"] is not None}
    if zoning:
        heaters.update(zoning["assist"])
    if heaters and "electric_trim" not in b["shared_air"]:
        raise ValueError("Previous local heat no longer permitted")
    plan = bank_plan.plan(
        model, b, hashes, heaters=heaters, flow_floors=flows, zoning=zoning
    )
    for unit in plan["banks"]:
        served = unit["rooms"]
        modes = {(settings[k]["reset"], settings[k]["winter_limit"]) for k in served}
        if len(modes) != 1:
            raise ValueError("Reconfigured bank combines differing prior sequences")
        ((reset, upper),) = modes
        unit["reset"] = reset
        if upper is not None:
            unit["winter_limit"] = upper
        unit["trim_target"] = {k: settings[k]["trim"] for k in served if k in heaters}
        if zoning:
            for k in zoning["assist"]:
                if k in served:
                    unit["trim_target"][k] = 0.7
        seasonal = {
            k: deepcopy(settings[k]["seasonal"])
            for k in served
            if settings[k]["seasonal"]
        }
        if seasonal:
            unit["seasonal_trim"] = seasonal
        bank_season.validate(unit)
    return plan
