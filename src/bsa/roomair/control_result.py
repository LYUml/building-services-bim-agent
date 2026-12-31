"""Compare annual alternatives against the same hours, rooms and rating cases."""

from collections import Counter
import math

from .control_checks import MODES, room_checks, signature, startup_check, step_check


def assess(first, result, cfg):
    reasons = []
    for mode in MODES:
        a = first[mode]
        q = result[mode]
        if (
            set(q["zones"]) != set(a["zones"])
            or a["hours"] != 8760
            or q["hours"] != 8760
            or q.get("electricity_basis") != a.get("electricity_basis")
            or q.get("operation", {}).get("periods")
            != a.get("operation", {}).get("periods")
            or q["shgc"] != a["shgc"]
        ):
            raise ValueError("Different simulation scope")
        if not math.isfinite(a["total_kwh"]) or a["total_kwh"] < 0:
            raise ValueError("Invalid annual electricity reference")
        if (
            not math.isfinite(q["total_kwh"])
            or q["total_kwh"] < 0
            or q["total_kwh"] > a["total_kwh"] + cfg["max_extra_kwh"] + 1e-7
        ):
            reasons.append(mode + " annual allowance")
        if Counter(q["warnings"]) - Counter(a["warnings"]):
            reasons.append(mode + " new simulation warning")
        if "preheat" in cfg:
            if "startup" in a or "startup" in q or "refine_step_c" in cfg["preheat"]:
                if any(set(r.get("startup", {})) != set(r["zones"]) for r in (a, q)):
                    raise ValueError("Incomplete preheat coil evidence")
                reasons.extend(startup_check(a["startup"], q["startup"], mode))
                if "coil_steps" in a or "coil_steps" in q:
                    if any(
                        set(r.get("coil_steps", {})) != set(r["zones"]) for r in (a, q)
                    ):
                        raise ValueError("Incomplete HVAC time-step evidence")
                    reasons.extend(
                        step_check(a["coil_steps"], q["coil_steps"], mode)
                    )
            if not math.isfinite(a["hvac_peak_hour_kw"]) or a["hvac_peak_hour_kw"] < 0:
                raise ValueError("Invalid peak electricity reference")
            peak = q["hvac_peak_hour_kw"]
            if (
                not math.isfinite(peak)
                or peak < 0
                or peak
                > a["hvac_peak_hour_kw"] + cfg["preheat"]["max_extra_peak_kw"] + 1e-7
            ):
                reasons.append(mode + " peak allowance")
        for k, z in q["zones"].items():
            was = a["zones"][k]
            reasons.extend(f"{mode} {k} {why}" for why in room_checks(was, z))
    return reasons


def compact(report):
    return {
        mode: dict(
            total_kwh=q["total_kwh"],
            peak_kw=q["peak_hour_kw"],
            **(
                dict(hvac_peak_kw=q["hvac_peak_hour_kw"])
                if "hvac_peak_hour_kw" in q
                else {}
            ),
            warnings=len(q["warnings"]),
            **(
                dict(occupied_sha256=signature(q))
                if "occupied_states" in q
                else {}
            ),
            **(dict(startup=q["startup"]) if "startup" in q else {}),
            **(dict(coil_steps=q["coil_steps"]) if "coil_steps" in q else {}),
            rooms={
                k: dict(
                    heat_c=z["heat_c"],
                    comfort=z["comfort"]["inside_hours"],
                    sensitivity=z["sensitivity"]["inside_hours"],
                    hours=z["comfort"]["hours"],
                    unmet_h=z["unmet_cooling_h"] + z["unmet_heating_h"],
                )
                for k, z in q["zones"].items()
            },
        )
        for mode in MODES
        for q in [report[mode]]
    }


def choose(records, targets):
    if not targets:
        return 0, "No comfort change needed"
    choices = [i for i, r in enumerate(records[1:], 1) if not r["reasons"]]
    if not choices:
        return 0, "Hold original settings for review"
    return min(
        choices,
        key=lambda i: (
            records[i]["cases"]["base"]["total_kwh"],
            records[i]["cases"]["near_rating"]["total_kwh"],
            i,
        ),
    ), "Lowest annual electricity among passing changes"
