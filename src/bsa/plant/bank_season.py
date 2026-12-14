"""Test a two-season branch heat reset against the accepted constant settings."""

from contextlib import closing
from copy import deepcopy
import sqlite3

import numpy as np

from bsa.roomair import annual

POLICY = "seasonal-trim/1"


def discomfort(month, hour, values, k, s):
    occupied = np.isin(hour, s["awake_hours"])
    summer = (month >= 5) & (month <= 9)
    periods = {}
    for name, season in (("winter", ~summer), ("summer", summer)):
        active = occupied & season
        if not active.any():
            raise ValueError("No occupied hours for " + name)
        db = values(k, "Zone Mean Air Temperature", "C")[active]
        mrt = values(k, "Zone Mean Radiant Temperature", "C")[active]
        rh = values(k, "Zone Air Relative Humidity", "%")[active]
        counts = []
        for speed in ("vr_ms", "sensitivity_ms"):
            vote, dissatisfied = annual.pmv_ppd(
                db, mrt, s[speed], rh, s["met"], s[name + "_clo"]
            )
            if not (np.isfinite(vote).all() and np.isfinite(dissatisfied).all()):
                raise ValueError("Unavailable comfort sample in qualified room " + k)
            outside = (np.abs(vote) > s["pmv_limit"]) | (dissatisfied > s["ppd_limit"])
            counts.append(
                dict(
                    warm=int(np.sum(outside & (vote > 0))),
                    cold=int(np.sum(outside & (vote < 0))),
                )
            )
        periods[name] = counts
    return periods


def reversal(periods):
    def net(k):
        return sum(t["warm"] - t["cold"] for t in periods[k])

    return net("winter") > 0 and net("summer") < 0


def profiles(folder, s, records):
    """Read each relevant handler once, from verified simulation folders."""
    from . import bank_domains

    if not records:
        return
    if bank_domains.enabled(s):
        for tag in sorted({r["unit"] for r in records.values()}):
            raw = bank_domains.series(folder, tag)
            for key in sorted(records):
                if records[key]["unit"] == tag:
                    yield key, raw
    else:
        with closing(
            sqlite3.connect(
                (folder / "eplusout.sql").resolve().as_uri() + "?mode=ro", uri=True
            )
        ) as db:
            raw = annual.series(db)
            for key in sorted(records):
                yield key, raw


def propose(plan, baseline, folder, s):
    """Limit the extra search to one candidate and the existing emitters."""
    eligible = {
        k
        for unit in plan["banks"]
        for k, v in unit.get("trim_target", {}).items()
        if 0.15 < v < 0.85 and baseline["zones"][k]["trim_kwh"] > 0
    }
    if not eligible or s["summer_clo"] >= s["winter_clo"]:
        return None
    data = {}
    for k, raw in profiles(
        folder, s, {key: baseline["zones"][key] for key in eligible}
    ):
        evidence = discomfort(*raw, k, s)
        if reversal(evidence):
            data[k] = evidence
    if not data:
        return None
    revised = deepcopy(plan)
    for unit in revised["banks"]:
        reset = {k: dict(winter=0.15, summer=0.85) for k in unit["rooms"] if k in data}
        if reset:
            unit["seasonal_trim"] = reset
    return revised, data


def compare(base, trial, banks):
    """Preserve zone-level losses, including those hidden by an unchanged minimum."""
    if trial["zones"].keys() != base["zones"].keys():
        raise ValueError("Seasonal reset changed served scope")
    touched = {k for u in banks if u.get("seasonal_trim") for k in u["rooms"]}
    if not touched:
        raise ValueError("No seasonal bank")
    changed = {}
    holds = []
    for k, r in trial["zones"].items():
        old = base["zones"][k]
        if any(
            r[p] != old[p]
            for p in ("unit", "people", "supply_lps", "outdoor_lps", "trim_w")
        ):
            raise ValueError("Seasonal duty or equipment changed " + k)
        hours = [
            r[p]["inside_hours"] - old[p]["inside_hours"]
            for p in ("comfort", "sensitivity")
        ]
        unmet = r["unmet_h"] - old["unmet_h"]
        energy = r["trim_kwh"] - old["trim_kwh"]
        if hours != [0, 0] or abs(unmet) > 1e-6 or abs(energy) > 1e-6:
            changed[k] = dict(inside_h=hours, unmet_h=unmet, trim_kwh=energy)
        # A single hourly PMV crossing is retained. No such tolerance is used
        # for room setpoint duration, unaffected systems or hard brief limits.
        remote = k not in touched and (
            hours != [0, 0] or abs(unmet) > 1e-6 or abs(energy) > 0.1
        )
        if min(hours) < -1 or unmet > 1e-6 or remote:
            holds.append(k)
    if any(
        trial[name] < base[name] - 1e-9 for name in ("min_comfort", "min_sensitivity")
    ):
        holds.append("worst_room")
    if trial["hvac_peak_hour_kw"] > base["hvac_peak_hour_kw"] * 1.01:
        holds.append("peak")
    if trial["status"] != "pass":
        holds.append("service")
    delta = trial["hvac_kwh"] - base["hvac_kwh"]
    if delta >= -0.1:
        holds.append("energy")
    return dict(
        rooms=changed,
        delta_kwh=delta,
        delta_peak_kw=trial["hvac_peak_hour_kw"] - base["hvac_peak_hour_kw"],
        holds=holds,
    )


def temperatures(reset, loads):
    return tuple(
        loads["heat_c"] + reset[k] * (loads["cool_c"] - loads["heat_c"])
        for k in ("winter", "summer")
    )


def registers(banks, loads):
    return {
        k: list(temperatures(t, loads))
        for bank in banks
        for k, t in bank.get("seasonal_trim", {}).items()
    }


def validate(unit):
    for k, targets in unit.get("seasonal_trim", {}).items():
        nominal = unit.get("trim_target", {}).get(k)
        if not (
            k in unit["rooms"]
            and nominal is not None
            and set(targets) == {"winter", "summer"}
            and all(type(t) in (int, float) for t in targets.values())
            and 0 <= targets["winter"] < nominal < targets["summer"] <= 1
            and any(
                n["kind"] == "heater" and n["room"] == k
                for n in unit["network"]["nodes"].values()
            )
        ):
            raise ValueError("Invalid seasonal trim " + k)
