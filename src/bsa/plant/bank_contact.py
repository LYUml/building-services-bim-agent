"""Close the coil bypass on a rejected supersaturated mixing state."""

from copy import deepcopy
import math

import numpy as np

POLICY = "full_contact_at_dew_point"
TITLE = "Cooling coil bypass and saturation"


def trigger(b, outcome):
    """Only retry an observed saturation fault in a system allowing bypass."""
    if not outcome or b.get("shared_air", {}).get("coil_bypass") is not True:
        return {}
    return {
        k: r["state_hold_h"]
        for k, r in outcome.get("systems", {}).items()
        if "saturation" in r.get("issues", []) and r.get("state_hold_h", 0) > 0
    }


def activate(design):
    updated = deepcopy(design)
    for bank in updated["banks"]:
        bank["coil_contact"] = POLICY
    return updated


def sequence(bank, b):
    """Inside the dehumidification branch, before any startup capacity limit.

    At the target humidity a saturated full-stream exit is warmer than
    the infeasible bypass mix. Retain the fan and trim targets. Never
    warm an exit beyond the required pre-fan state to claim feasibility.
    """
    if bank["coil_contact"] != POLICY or b["shared_air"].get("coil_bypass") is not True:
        raise ValueError("Unsupported cooling coil bypass response")
    return [
        "IF (Tdry < DewOut) && (Tpre >= DewOut)",
        "SET ContactRun = 1",
        "SET WetDrop = DewOut - Tdry",
        "SET CoilTarget = DewOut",
        "ENDIF",
    ]


def measure(bank, b, val, key, on):
    sequence(bank, b)
    active = val("EMS", key + " WetMode", "")
    gap = val("EMS", key + " WetGap", "K")
    if (
        active.shape != on.shape
        or gap.shape != on.shape
        or not np.isfinite(active).all()
        or not np.isfinite(gap).all()
        or np.any((active < 0) | (active > 1 + 1e-8) | (gap < 0))
        or np.any((gap > 0) != (active > 0))
        or np.any(active[~on] > 0)
    ):
        raise ValueError("Invalid bypass request history " + key)
    return dict(
        request_h=float(active.sum()),
        dew_deficit_kh=float(gap.sum()),
        hours_touched=int(np.count_nonzero(active)),
        policy=POLICY,
    )


def check(selected, actual):
    def records(d):
        return {
            k: u["coil_contact"]
            for k, u in d.get("systems", {}).items()
            if "coil_contact" in u
        }

    before, after = records(selected), records(actual)
    if before.keys() != after.keys() or any(
        v["policy"] != after[k]["policy"]
        or v["hours_touched"] != after[k]["hours_touched"]
        or any(
            not math.isclose(v[n], after[k][n], rel_tol=0, abs_tol=1e-4)
            for n in ("request_h", "dew_deficit_kh")
        )
        for k, v in before.items()
    ):
        raise ValueError("Changed coil bypass response after native reopen")


def pages(record, annual, page, text, row, checks):
    units = annual["systems"]
    before = record["wet_hold_h"]
    keys = sorted(set(units) | set(before))
    checks.append(TITLE)
    cols = [40, 126, 222, 323, 426, 534, 644, 738]
    for start in range(0, len(keys), 13):
        page(
            TITLE,
            "Design simulation    /    Full contact requested only when bypass mixing would fall below the dew point.",
        )
        row(
            135,
            cols,
            [
                "UNIT",
                "HOLD h",
                "REQUEST h",
                "HOURS HIT",
                "GAP Kh",
                "FINAL h",
                "COOL kWh",
                "TRIM kWh",
            ],
            True,
        )
        for i, k in enumerate(keys[start : start + 13]):
            result = units.get(k)
            values = [k, f"{before.get(k, 0):.3f}"]
            if result:
                state = result["coil_contact"]
                values.extend(
                    [
                        f"{state['request_h']:.3f}",
                        str(state["hours_touched"]),
                        f"{state['dew_deficit_kh']:.3f}",
                        f"{result['state_hold_h']:.3f}",
                        f"{result['cooling_kwh_th']:.1f}",
                        f"{result['central_reheat_kwh_th']:.1f}",
                    ]
                )
            else:
                values.extend(["-"] * 6)
            row(157 + i * 20, cols, values)
        text(
            36,
            429,
            "HOLD is the rejected saturation time before this control. FINAL is the residual time after all selected changes. A dash means a retired tag.",
            9.5,
        )
        text(
            36,
            449,
            "REQUEST integrates calls for full coil contact before start-up limits. HOURS HIT counts affected hours. GAP sums the predicted dew point deficit.",
            9.5,
        )
        text(
            36,
            469,
            "Use the same humidity target. A full-stream saturated exit allows the fan and central trim to recover the supply setpoint.",
            9.5,
        )
        text(
            36,
            489,
            "COOL and TRIM are selected thermal duties in kWh. Inlet saturation, coil capacity and final supply conditions still require independent checks.",
            9.5,
        )
        text(
            36,
            514,
            "Verify the actual coil, bypass actuator, leaving state and control sequence with the supplier before installation.",
            10,
            True,
        )
