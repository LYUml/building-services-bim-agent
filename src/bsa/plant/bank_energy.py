"""Compare electric reheat and mixed-air outdoor demand after a change in zoning."""

from copy import deepcopy
import math

from . import bank_season


def winter(plan, result, assisted):
    """Only lower new heating requests that drew power in a seasonal trial."""
    trial = deepcopy(plan)
    reduced = []
    for unit in trial["banks"]:
        for k, t in unit.get("seasonal_trim", {}).items():
            if k in assisted and result["zones"][k]["trim_kwh"] > 0 and t["winter"] > 0:
                reduced.append(k)
                t["winter"] = 0.0
        bank_season.validate(unit)
    return (trial, sorted(reduced)) if reduced else (None, [])


def bottlenecks(plan, changed, minimum, increment):
    """A critical mixed-air room can force over-ventilation in every other branch."""
    floors = {}
    for unit in plan["banks"]:
        rooms = unit["rooms"]
        if len(rooms) < 2:
            continue
        shares = {
            k: r["duty"]["program"]["outdoor_lps"] / r["flow_lps"]
            for k, r in rooms.items()
        }
        worst = max(shares.values())
        if worst <= minimum:
            continue
        critical = {
            k for k, v in shares.items() if math.isclose(v, worst, rel_tol=1e-8)
        }
        if critical <= changed:
            for k in sorted(critical):
                floors[k] = rooms[k]["flow_lps"] + increment
    return floors


def outside(plan):
    return math.fsum(u["performance"]["plant"]["outdoor_m3h"] for u in plan["banks"])


def retune(original, revised):
    """Reapply exactly the seasonal trial to a freshly sized network."""
    controls = {u["tag"]: u for u in original["banks"]}
    if (
        len(controls) != len(original["banks"])
        or len(controls) != len(revised["banks"])
        or controls.keys() != {u["tag"] for u in revised["banks"]}
    ):
        raise ValueError("Different service groups during airflow refinement")
    for unit in revised["banks"]:
        old = controls[unit["tag"]]
        if unit["rooms"].keys() != old["rooms"].keys():
            raise ValueError("Room group changed during airflow refinement")
        if "seasonal_trim" in old:
            unit["seasonal_trim"] = deepcopy(old["seasonal_trim"])
        bank_season.validate(unit)


def refine(
    model,
    b,
    hashes,
    before,
    changed,
    zoning,
    candidates,
    accepted,
    test,
    screen,
    eligible,
    attempts,
):
    """At most two additional whole-floor trials. Never sacrifice a feasible rollback."""
    from .bank_response import restore

    def best():
        return min(
            eligible,
            key=lambda name: (
                attempts[name]["electric_kwh"],
                attempts[name]["installed_w"],
                name,
            ),
        )

    parent = best()
    plan = candidates[parent]
    record = dict(parent=parent)
    trial, reduced = winter(plan, accepted[parent], zoning["assist"])
    if trial is not None:
        record["winter_rooms"] = reduced
        response = test(
            "minimum",
            "Reduce new winter trim requests to the occupied heating setpoint",
            initial=trial,
            reset="seasonal",
        )
        screen("minimum", trial, response)
    air = b["shared_air"]
    if "return_air" not in air:
        return record
    current = best()
    source = candidates[current]
    floors = bottlenecks(
        source, changed, air["return_air"]["minimum_fraction"], air["step_lps"]
    )
    if not floors:
        return record
    detail = record["ventilation"] = dict(
        parent=current, minimum_lps=floors, before_m3h=outside(source)
    )
    try:
        trial = restore(model, b, hashes, before, zoning=zoning, increase=floors)
        retune(source, trial)
    except ValueError as exc:
        detail["infeasible"] = str(exc)
        return record
    detail["after_m3h"] = outside(trial)
    if detail["after_m3h"] >= detail["before_m3h"] - 1e-6:
        detail["infeasible"] = "No reduction in total outdoor air"
        return record
    response = test(
        "fraction",
        "Increase critical room flow to reduce surplus common outdoor air",
        initial=trial,
        reset="seasonal",
        floors=floors,
    )
    screen("fraction", trial, response)
    return record
