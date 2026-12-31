"""First-hour moisture controls and their measured operating limits."""

import numpy as np

from . import bank_startup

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
