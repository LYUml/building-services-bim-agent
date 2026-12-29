"""Airflow checks on named terminal duties and supply measurements in L/s."""

import math


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def finding(check, status, components, **evidence):
    return dict(check=check, status=status, components=components, evidence=evidence)


def status(rows):
    values = {row["status"] for row in rows}
    if "fail" in values:
        return "fail"
    return "pending" if "pending" in values or not values else "pass"


def _duty(check, components, target, observed, tolerance):
    if not (finite(observed) and finite(target)):
        verdict = "pending"
    else:
        verdict = "pass" if abs(observed - target) <= tolerance else "fail"
    return finding(check, verdict, components, design_l_s=target, observed_l_s=observed)


def duty_findings(expected, measured, supply_flow, tolerance, *, discharge_targets=None):
    """Check each terminal, the room sum and the discharge, which may serve other rooms."""
    rows = [
        _duty("terminal_duty", [mark], design, measured.get(mark), tolerance)
        for mark, design in expected.items()
    ]
    total = sum(expected.values()) if all(map(finite, expected.values())) else None
    actual = (
        sum(measured[m] for m in expected)
        if all(finite(measured.get(m)) for m in expected)
        else None
    )
    supply_target = total
    if discharge_targets is not None:
        supply_target = sum(discharge_targets) if all(map(finite, discharge_targets)) else None
    rows.append(_duty("terminal_sum", list(expected), total, actual, tolerance))
    rows.append(_duty("supply_discharge", list(expected), supply_target, supply_flow, tolerance))
    return rows
