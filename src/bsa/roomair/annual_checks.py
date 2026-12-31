"""Review EnergyPlus warnings, numerical agreement and occupied thermal comfort."""

import numpy as np

from .comfort import pmv_ppd


def equal(a, b, why):
    if not np.allclose(a, b, rtol=1e-6, atol=1e-5):
        raise ValueError("Annual mismatch: " + why)


def comfort(t, mrt, rh, month, awake, s, speed, *, audit=None, trace=None):
    warm = (month >= 5) & (month <= 9)
    pmv = np.full(len(t), np.nan)
    ppd = pmv.copy()
    for include, name in ((warm, "summer_clo"), (~warm, "winter_clo")):
        i = include & awake
        if i.any():
            pmv[i], ppd[i] = pmv_ppd(t[i], mrt[i], speed, rh[i], s["met"], s[name])
    denominator = int(awake.sum())
    if not denominator:
        raise ValueError("No occupied hours")
    valid = awake & np.isfinite(pmv) & np.isfinite(ppd)
    inside = valid & (np.abs(pmv) <= s["pmv_limit"]) & (ppd <= s["ppd_limit"])
    passed = int(inside.sum())
    if trace is not None:
        output, name = trace
        states = np.where(
            ~valid, "?", np.where(inside, "P", np.where(pmv < 0, "C", "W"))
        )
        output[name] = "".join(states[awake].tolist())
    if audit is not None:
        from .comfort_hours import analyse

        output, name, hot, cool = audit
        output[name] = analyse(awake, pmv, ppd, t, mrt, rh, hot, cool, s)
    fraction = passed / denominator
    return dict(
        vr_ms=speed,
        hours=denominator,
        inside_hours=passed,
        unavailable_hours=denominator - int(valid.sum()),
        fraction=fraction,
        pmv_p05_p50_p95=np.percentile(pmv[valid], [5, 50, 95]).tolist()
        if valid.any()
        else None,
        ppd_p95=float(np.percentile(ppd[valid], 95)) if valid.any() else None,
        status="fail"
        if fraction < s["comfort_fraction"]
        else "review"
        if denominator != int(valid.sum())
        else "pass",
    )


def reviewed_warnings(path):
    warnings = [
        line.strip()
        for line in path.read_text(errors="replace").splitlines()
        if "Warning **" in line
    ]
    if any("not fully enclosed" in line.lower() for line in warnings):
        raise ValueError("Thermal zone not fully enclosed. Inspect " + str(path))
    return warnings
