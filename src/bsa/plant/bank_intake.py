"""Move one straight make-up circuit within its original wall, then re-solve.

Only consider an exact match for length, fan, service and air duties.
Wind alignment is a sensitivity. The hard acoustic and spacing limits
remain in the ordinary service solver.
"""

from collections import Counter
import math

import numpy as np

from bsa.field import spaces
from . import bank_exhaust_route, bank_branches, bank_weather, bank_routes, wind_exposure
from .intake_checks import (
    counts as counts,
    improvement as improvement,
    source_set as source_set,
    confirm as confirm,
)

NAME = "intake"


def equivalent(a, b):
    return (
        all(a[k] == b[k] for k in ("entry", "fan_offset_m", "duty"))
        and all(
            a["cut"][k] == b["cut"][k] for k in ("guid", "axis", "opening_m", "depth_m")
        )
        and a["network"]["ducts"].keys() == b["network"]["ducts"].keys()
        and all(
            all(d[f] == b["network"]["ducts"][k][f] for f in ("mm", "q", "m", "pa"))
            for k, d in a["network"]["ducts"].items()
        )
    )


def sound_delta(old, new):
    a = {w["id"]: w["total_dba"] for w in old["windows"]}
    b = {w["id"]: w["total_dba"] for w in new["windows"]}
    if (
        not a
        or a.keys() != b.keys()
        or len(a) != len(old["windows"])
        or len(b) != len(new["windows"])
    ):
        raise ValueError("Changed outdoor receiver coverage")
    return max(b[k] - a[k] for k in a)


def propose(m, b, plan, annual, folder):
    dx = plan.get("heat_rejection", {})
    if "separate_exhaust" not in plan or "combined" not in dx:
        return None, {}
    series, cooling = bank_weather.read(m, b, dict(plan, annual=annual), folder)
    sim = b["simulation"]
    report = dict(
        status="retained", shifts_deg=list(wind_exposure.SHIFTS), site_verified=False
    )
    if not np.isfinite(
        series[:, np.isin(np.arange(8760) % 24 + 1, sim["operating_hours"])]
    ).all():
        return None, dict(
            report, reason="Missing wind observations during scheduled operation"
        )
    air = bank_branches.conditions(b)
    scene = spaces.parse(m)[m["zones"][0]["floor"]]
    choices = bank_exhaust_route.prepare(m, scene, air)
    original = plan["separate_exhaust"]["circuits"]
    fixed = {k: [v for v in choices[k] if v[0] == row] for k, row in original.items()}
    if any(not options for options in fixed.values()):
        return None, dict(
            report, reason="Original route outside ordinary wall candidates"
        )
    src = source_set(plan, sim)
    held = Counter()
    best = None
    rank = None
    examined = 0
    for tag, row in sorted(original.items()):
        mark = row["entry"]["hood"]
        if not mark.startswith("OA"):
            continue
        start = row["network"]["nodes"][mark]
        try:
            old = counts(mark, start, src, series, cooling)
        except ValueError as exc:
            held[str(exc)] += 1
            continue
        for variant in choices[tag]:
            alt = variant[0]
            if alt == row or not equivalent(row, alt):
                continue
            examined += 1
            end = alt["network"]["nodes"][mark]
            try:
                new = counts(mark, end, src, series, cooling)
                saving = improvement(old, new)
                if saving <= 0:
                    held["No reduction without a worse direction or source"] += 1
                    continue
                restricted = dict(fixed)
                restricted[tag] = [variant]
                solve = bank_routes.coordinated_services(
                    m, b, scene, air, route_choices=restricted
                )
                result = solve(plan["banks"])
                changed = result["heat_rejection"]
                if (
                    result.get("condensate") != plan.get("condensate")
                    or changed["pairs"] != dx["pairs"]
                    or result["separate_exhaust"]["clean_w"]
                    != plan["separate_exhaust"]["clean_w"]
                ):
                    held["Other plant or duty changed"] += 1
                    continue
                delta = sound_delta(dx["combined"], changed["combined"])
                # Study tolerance, one displayed hundredth. The original
                # receiver budget including reserve has already been enforced.
                if delta > 0.01:
                    held["Receiver increase above 0.01 dB"] += 1
                    continue
            except ValueError as exc:
                held[str(exc)] += 1
                continue
            travel = math.dist(start["xyz"], end["xyz"])
            score = (-saving, delta, travel, tag)
            if rank is None or score < rank:
                best = dict(plan, **result)
                rank = score
                report.update(
                    circuit=tag,
                    hood=mark,
                    from_m=start["xyz"],
                    to_m=end["xyz"],
                    wall=row["cut"]["guid"],
                    travel_m=travel,
                    before=old,
                    after=new,
                    fewer_pair_hours=saving,
                    max_receiver_delta_db=delta,
                )
    report.update(examined=examined, rejected=dict(held))
    if best is None:
        report["reason"] = "No equal-duty move improved all required comparisons"
    return best, report


def compare(m, b, parent, candidates, results, attempts, test, folder):
    from .bank_result import check_rooms

    base = results[parent]
    option, study = propose(m, b, candidates[parent], base, folder / parent)
    if not study:
        return parent, {}
    study["parent"] = parent
    if option is None:
        return parent, study
    route = attempts[parent]
    proposed = test(
        NAME,
        "Reduce downwind intake exposure at the same air duties",
        initial=option,
        reset=route["reset"],
        targets=route["trim_target"],
        floors=route["flow_floors"],
    )
    try:
        if (
            proposed["status"] != "pass"
            or abs(proposed["hvac_kwh"] - base["hvac_kwh"]) > 1e-6
        ):
            raise ValueError("Annual service or electricity changed")
        check_rooms(base, proposed)
        if proposed["systems"] != base["systems"]:
            raise ValueError("Changed hourly plant totals")
    except ValueError as exc:
        return parent, dict(study, reason=str(exc))
    attempts[NAME]["parent"] = parent
    return NAME, dict(study, status="selected")
