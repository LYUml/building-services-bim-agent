"""Trace the binding thermal duties before changing the number of real units."""

import math

DUTIES = ("cooling_w", "sensible_w", "latent_w", "heating_w")


def targets(load, margin):
    if type(margin) not in (int, float) or not math.isfinite(margin) or margin < 1:
        raise ValueError("Invalid selection margin")
    required = {k: load[k] * margin for k in DUTIES}
    if any(not math.isfinite(x) or x < 0 for x in required.values()):
        raise ValueError("Invalid room duty")
    return required


def available(row, count=1):
    if type(count) is not int or count < 1:
        raise ValueError("Use a positive number of identical pairs")
    return dict(
        cooling_w=row[2] * count,
        sensible_w=row[3] * count,
        latent_w=(row[2] - row[3]) * count,
        heating_w=row[4] * count,
    )


def select(required, devices, count=1):
    for row in sorted(devices, key=lambda t: t[2]):
        caps = available(row, count)
        if all(caps[k] >= required[k] for k in DUTIES):
            return row
    raise ValueError("No paired unit meets all duties")


def diagnose(load, b):
    """Count identical pairs only. No inference about placements, noise or efficiency."""
    required = targets(load, b["loads"]["margin"])
    result = []
    for row in sorted(b["devices"], key=lambda d: d[2]):
        cap = available(row)
        short = {k: required[k] - cap[k] for k in DUTIES if required[k] > cap[k]}
        min_count = max(1, max(math.ceil(required[k] / cap[k]) for k in DUTIES))
        # At a floating point boundary use the same inequality as selection.
        if any(v < required[k] for k, v in available(row, min_count).items()):
            min_count += 1
        if min_count > 1 and all(
            v >= required[k] for k, v in available(row, min_count - 1).items()
        ):
            min_count -= 1
        result.append(
            dict(
                indoor=row[0],
                outdoor=row[1],
                capacity_w=cap,
                shortfall_w=short,
                minimum_identical_pairs=min_count,
            )
        )
    return dict(
        required_w=required,
        margin=b["loads"]["margin"],
        alternatives=result,
        minimum_pairs=min(t["minimum_identical_pairs"] for t in result),
        source=b["references"]["units"],
        basis="Whole-room thermal duties with selection margin, no diversity. Parallel capacity alone does not verify distribution, part-load control or simultaneous operation.",
        selected=False,
        installation_verified=False,
    )
