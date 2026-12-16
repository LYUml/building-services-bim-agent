"""Reduce concurrent cooling and electric trim before occupied service.

The plant can mix around a wet coil. Solve for the least treated fraction
which maintains discharge temperature without negative reheat and keeps
supply moisture below the design room limit during the first start hour.
The normal latent calculation resumes before anyone arrives.
"""

from copy import deepcopy
import math

import numpy as np

from . import bank_season, bank_startup


NAME = "prestart"
TITLE = "Preconditioning and peak electricity"
POLICY = "first_hour_wet_bypass"


def hour(s):
    """Hourly SQL is end labelled. Require an uninterrupted recovery hour."""
    running = s["operating_hours"]
    start = min(running)
    arrival = min(s["awake_hours"])
    if arrival - start < 2 or not set(range(start, arrival + 1)) <= set(running):
        return None
    return start


def setting(b):
    air = b["shared_air"]
    if "heat_rejection" not in air or air.get("coil_bypass") is not True:
        return None
    start = hour(b["simulation"])
    if start is None:
        return None
    return dict(policy=POLICY, hour_end=start, limit_w=air["room_w"])


def validate(bank, b):
    rule = setting(b)
    if (
        not rule
        or bank["prestart"] != rule
        or bank.get("startup") != bank_startup.POLICY
    ):
        raise ValueError("Unapproved preconditioning sequence")
    return rule


def sequence(rule):
    # At treated fraction f the residual trim per kg dry air is
    # Trim - (1-f) * [Cold - (Wmix-Ws)*(2501000+1860*Ts)].
    # Independently require Wmix - f*(Wmix-Ws) <= limit. Never lift
    # the original capacity limit or change the temperature request.
    return [
        "SET RequestedTs = Ts",
        f"IF (Hour == {rule['hour_end'] - 1}) && (Trim > 0) && (Wmix > (Ws + 0.00000001))",
        "SET MoistLoad = (Wmix - Ws) * (2501000 + (1860 * Ts))",
        "SET Sensible = Cold - MoistLoad",
        "SET DemandCap = 0",
        "IF Sensible > Trim",
        "SET DemandCap = Cold * (1 - (Trim / Sensible))",
        "ENDIF",
        f"SET Guard = @Max 0 (Wmix - {rule['limit_w']:.10f})",
        "SET FloorDuty = Cold * (Guard / (Wmix - Ws))",
        "SET DemandCap = @Max DemandCap FloorDuty",
        "IF (DemandCap < MaxCold) && (DemandCap < Cold)",
        "SET RevisedTrim = Trim - ((1 - (DemandCap / Cold)) * Sensible)",
        "IF RevisedTrim <= MaxTrim",
        "SET MaxCold = DemandCap",
        "SET PeakClip = 1",
        "ENDIF",
        "ENDIF",
        "ENDIF",
    ]


def verify_step(rule):
    return [
        "IF PeakClip > 0",
        f"IF (Ws > {rule['limit_w'] + 1e-8:.10f}) || ((@Abs (Ts - RequestedTs)) > 0.001)",
        "SET PeakFault = 1",
        "ENDIF",
        "ENDIF",
    ]


def measure(bank, b, key, q, val, hour_end):
    rule = validate(bank, b)
    active = val("EMS", key + " Prestart", "")
    fault = val("EMS", key + " PrestartFault", "")
    window = hour_end == rule["hour_end"]
    awake = np.isin(hour_end, b["simulation"]["awake_hours"])
    if (
        any(
            x.shape != window.shape or not np.isfinite(x).all() for x in (active, fault)
        )
        or np.any(active[~window] != 0)
        or np.any((active < 0) | (active > 1 + 1e-8) | (active > q["Limited"] + 1e-8))
        or np.any((fault < 0) | (fault > active + 1e-8))
    ):
        raise ValueError("Invalid preconditioning history " + key)
    return dict(
        **rule,
        duration_h=float(active.sum()),
        hours_touched=int(np.count_nonzero(active)),
        fault_h=float(fault.sum()),
        start_max_w=float(q["Humidity"][window].max()),
        occupied_max_w=float(q["Humidity"][awake].max()),
    )


def check(before, after):
    def traces(data):
        return {
            k: v["prestart"]
            for k, v in data.get("systems", {}).items()
            if "prestart" in v
        }

    old, new = traces(before), traces(after)
    if old.keys() != new.keys():
        raise ValueError("Changed preconditioning units after native reopening")
    for k, t in old.items():
        u = new[k]
        if (
            any(
                t[f] != u[f] for f in ("policy", "hour_end", "limit_w", "hours_touched")
            )
            or u["fault_h"] != 0
            or abs(t["duration_h"] - u["duration_h"]) > 1e-4
            or any(abs(t[f] - u[f]) > 1e-8 for f in ("start_max_w", "occupied_max_w"))
        ):
            raise ValueError(
                "Changed preconditioning history after native reopening " + k
            )


def profiles(folder, s, design, result):
    """Sum simultaneous demand including resistance trim and separate fans."""
    units = {"AH" + u["tag"]: u for u in design["banks"]}
    people = result["zones"]
    power = np.zeros(8760)
    duties = {}
    loads = {}
    for k, (_, h, val) in bank_season.profiles(folder, s, people):
        occupied = np.isin(h, s["awake_hours"])
        loads[k] = (
            val(k, "Zone Mean Air Temperature", "C")[occupied],
            val(k, "Zone Air Relative Humidity", "%")[occupied],
        )
        key = people[k]["unit"]
        if key in duties:
            continue
        bank = units[key]
        fans = sum(bank["performance"]["plant"]["fan_electric_kw"])
        fans += bank.get("separate_fan_w", 0) / 1000
        power += np.isin(h, s["operating_hours"]) * fans
        c, heat, r, local = [
            val("EMS", key + " " + name, "W") / 1000
            for name in ("Cooling", "Heating", "Reheat", "Branch")
        ]
        power += c / s["base_cooling_cop"] + heat / s["base_heating_cop"] + r + local
        duties[key] = c, r
    if (
        duties.keys() != units.keys()
        or not math.isclose(float(power.sum()), result["hvac_kwh"], abs_tol=1e-6)
        or not math.isclose(
            float(power.max()), result["hvac_peak_hour_kw"], abs_tol=1e-6
        )
    ):
        raise ValueError("Unreconciled preconditioning demand")
    i = int(power.argmax())
    return dict(
        peak_kw=float(power[i]),
        hour_index=i + 1,
        hour_end=i % 24 + 1,
        kwh=result["hvac_kwh"],
        cooling_kw_th={k: float(v[0][i]) for k, v in duties.items()},
        reheat_kw={k: float(v[1][i]) for k, v in duties.items()},
    ), loads


def review(source, trial, before, after):
    """The design service and the occupied response of every room are protected."""
    if (
        source["zones"].keys() != trial["zones"].keys()
        or source["systems"].keys() != trial["systems"].keys()
    ):
        raise ValueError("Changed coverage during preconditioning")
    holds = []
    differences = {}
    for k, old in source["zones"].items():
        t = trial["zones"][k]
        if any(
            t[f] != old[f]
            for f in (
                "unit",
                "people",
                "trim_w",
                "outdoor_lps",
                "supply_lps",
                "min_on_lps",
            )
        ):
            raise ValueError("Changed design duty during preconditioning " + k)
        temp, rh = [
            float(np.max(np.abs(a - b)))
            for a, b in zip(after[k], before[k], strict=True)
        ]
        differences[k] = dict(max_c=temp, max_rh_points=rh)
        if (
            not (temp <= 0.01 and rh <= 0.01)
            or any(t[f] > old[f] + 1e-6 for f in ("heat_unmet_h", "cool_unmet_h"))
            or any(
                t[f]["inside_hours"] < old[f]["inside_hours"]
                for f in ("comfort", "sensitivity")
            )
        ):
            holds.append(k)
    for k, old in source["systems"].items():
        t = trial["systems"][k]
        if t.get("peak_drain_kg_h", 0) > old.get("peak_drain_kg_h", 0) + 1e-6:
            holds.append(k + "/drain")
    peak = source["hvac_peak_hour_kw"]
    if trial["status"] != "pass":
        holds.append("service")
    if trial["hvac_kwh"] > source["hvac_kwh"]:
        holds.append("electricity")
    if peak - trial["hvac_peak_hour_kw"] < max(0.1, 0.01 * peak):
        holds.append("peak")
    return dict(holds=holds, occupied=differences)


def compare(m, b, parent, candidates, results, attempts, test, basis, folder):
    plan = candidates[parent]
    base = results[parent]
    rule = setting(b)
    if not rule:
        return parent, {}
    before, occupied = profiles(folder / parent, b["simulation"], plan, base)
    eligible = [
        k
        for k in sorted(before["cooling_kw_th"])
        if before["cooling_kw_th"][k] > 0 and before["reheat_kw"][k] > 0
    ]
    if before["hour_end"] != rule["hour_end"] or not eligible:
        return parent, {}
    proposal = deepcopy(plan)
    for unit in proposal["banks"]:
        if "AH" + unit["tag"] in eligible:
            unit["prestart"] = rule
    first = attempts[parent]
    alt = test(
        NAME,
        "Reduce simultaneous cooling and reheat in the first unoccupied hour",
        initial=proposal,
        reset=first["reset"],
        targets=first["trim_target"],
        floors=first["flow_floors"],
    )
    after, updated = profiles(folder / NAME, b["simulation"], proposal, alt)
    effect = review(base, alt, occupied, updated)
    stages = {k: v["prestart"] for k, v in alt["systems"].items() if "prestart" in v}
    if sorted(stages) != eligible:
        raise ValueError("Changed preconditioning scope")
    if not any(v["duration_h"] for v in stages.values()):
        effect["holds"].append("inactive")
    if basis and not effect["holds"]:
        from . import bank_response, bank_revision

        state = bank_response.predicted(m, proposal, alt, b)
        checked = bank_revision.compare(
            basis["previous_issue_sha256"], basis["previous"], state
        )
        effect["regressions"] = checked["review"]
        if checked["review"]:
            effect["holds"].append("previous_issue")
    accepted = not effect["holds"]
    attempts[NAME].update(parent=parent, effect=effect)
    record = dict(
        status="selected" if accepted else "retained",
        parent=parent,
        before=before,
        trial=after,
        dispatch=stages,
        rule=rule,
        **effect,
    )
    return (NAME if accepted else parent), record


def note(bank):
    rule = bank["prestart"]
    h = rule["hour_end"]
    return f"Control AH{bank['tag']} {h - 1:02d}-{h:02d} wet bypass with reheat / supply limit {rule['limit_w'] * 1000:.3f} g/kg"


def legend(banks):
    active = {"AH" + u["tag"]: u["prestart"] for u in banks if "prestart" in u}
    if not active:
        return "Each unit uses a common discharge temperature and fixed room volumes."
    rule = next(iter(active.values()))
    labels = ", ".join(sorted(active))
    if any(row != rule for row in active.values()):
        raise ValueError("Inconsistent first-hour rules")
    if len(labels) > 28:
        labels = "See unit register"
    h = rule["hour_end"]
    return f"{labels}   {h - 1:02d}-{h:02d} wet bypass with reheat   {rule['limit_w'] * 1000:.3f} g/kg max"


def report(record, annual, page, text, row, checks):
    data = record["prestart_study"]
    rule = data["rule"]
    selected = data["status"] == "selected"
    before, trial = data["before"], data["trial"]
    h = rule["hour_end"]
    stage = data["dispatch"]
    checks.append(TITLE)
    labels = sorted(stage)
    for start in range(0, len(labels), 8):
        page(
            TITLE,
            "Annual simulation    /    First unoccupied operating hour only. Recover normal moisture control before occupancy.",
        )
        status = "Selected" if selected else "Rejected"
        summary = f"{status}    /    {h - 1:02d}:00 to {h:02d}:00    /    Supply limit {1000 * rule['limit_w']:.3f} g/kg dry air"
        text(36, 126, summary, 13, True)
        cols = [40, 154, 267, 378, 490, 613]
        row(
            154,
            cols,
            [
                "STUDY",
                "HOUR OF YEAR",
                "PEAK kW",
                "HVAC kWh",
                "COOL kW th",
                "CENTRAL REHEAT kW",
            ],
            True,
        )
        for i, (name, t) in enumerate(((data["parent"], before), ("Trial", trial))):
            row(
                174 + 18 * i,
                cols,
                [
                    name,
                    str(t["hour_index"]),
                    f"{t['peak_kw']:.4f}",
                    f"{t['kwh']:.3f}",
                    f"{sum(t['cooling_kw_th'].values()):.3f}",
                    f"{sum(t['reheat_kw'].values()):.3f}",
                ],
            )
        result = f"Reopened model    /    {annual['hvac_peak_hour_kw']:.4f} kW peak hourly mean    /    {annual['hvac_kwh']:.3f} kWh HVAC electricity"
        text(36, 218, result, 10, True)
        cols = [40, 144, 245, 350, 458, 565, 678]
        row(
            245,
            cols,
            [
                "TRIAL UNIT",
                "HOURS HIT",
                "ACTIVE h",
                "FAULT h",
                "START g/kg",
                "OCC g/kg",
                "ISSUED h",
            ],
            True,
        )
        for i, k in enumerate(labels[start : start + 8]):
            t = stage[k]
            actual = annual["systems"][k].get("prestart")
            row(
                265 + i * 17,
                cols,
                [
                    k,
                    str(t["hours_touched"]),
                    f"{t['duration_h']:.3f}",
                    f"{t['fault_h']:.4f}",
                    f"{1000 * t['start_max_w']:.3f}",
                    f"{1000 * t['occupied_max_w']:.3f}",
                    f"{actual['duration_h']:.3f}" if actual else "-",
                ],
            )
        changes = data["occupied"].values()
        why = (
            "No occupied comfort hours lost at either air speed."
            if selected
            else "Hold    /    " + ", ".join(data["holds"][:4])
        )
        text(36, 411, why, 10, True)
        text(
            36,
            431,
            "Largest absolute occupied change across rooms and hours    /    %.5f K    /    %.5f percentage points RH"
            % (
                max(t["max_c"] for t in changes),
                max(t["max_rh_points"] for t in changes),
            ),
        )
        for i, line in enumerate(
            [
                "The two power rows show coincident cooling and reheat at their own peak hours. Both estimates include fan power and local heat.",
                "ACTIVE and ISSUED integrate actual control time in each simulation. START and OCC are maximum hourly mean supply humidity ratios.",
                "With cooling and reheat active, mix around the coil only as far as the supply temperature, moisture limit and installed reheat permit.",
                "Reject a loss of comfort hours, extra unmet time, higher annual electricity or excess drainage. Check the retained study for every hold.",
                "Confirm latent performance, control resolution, reheat capacity and start-up behaviour on site. No measured demand or tariff saving.",
            ]
        ):
            text(36, 453 + 18 * i, line, 9.5)
