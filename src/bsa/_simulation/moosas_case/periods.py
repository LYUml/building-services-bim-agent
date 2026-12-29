"""Independently total the two hourly reports. Never combine site inputs with thermal loads."""

from math import fsum, isclose, isfinite

from ..annual_series import calendar_hours

INPUTS = ("heating_input_kwh", "cooling_input_kwh", "lighting_kwh", "equipment_kwh")
IDEAL = ("total_heating_kwh", "total_cooling_kwh", "sensible_heating_kwh", "sensible_cooling_kwh")


def _check(actual, expected):
    if not isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-8):
        raise ValueError("Independent hourly sums differ from the recorded energy")


def _append(row, keys, period):
    for k in keys:
        v = float(row[k])
        if not isfinite(v) or v < -1e-8:
            raise ValueError("Unexpected hourly energy in " + k)
        period[k].append(v)


def rollup(thermal, engine, hourly, months, ideal=None):
    """Map MOOSAS indices and optional EnergyPlus hour endings to one non-leap calendar."""
    if (engine is None) != (ideal is None):
        raise ValueError("Incomplete EnergyPlus check")
    if engine and (engine["hours"] != 8760 or not engine["completion_verified"]):
        raise ValueError("Missing annual completion evidence")
    if thermal["hours"] != 8760:
        raise ValueError("Expected one complete MOOSAS year")
    year = engine["calendar_year"] if engine else 2001
    fields = INPUTS + IDEAL if engine else INPUTS
    data = [{k: [] for k in fields} for _ in range(12)]
    samples = zip(calendar_hours(year), hourly, ideal if engine else (None,) * 8760, strict=True)
    for i, ((m, d, h), native, solver) in enumerate(samples, 1):
        if native["hour_ending"] != str(i):
            raise ValueError("Skipped or repeated MOOSAS hour")
        period = data[m - 1]
        _append(native, INPUTS, period)
        if engine:
            stamp = tuple(int(solver[k]) for k in ("year", "month", "day", "hour_ending"))
            if stamp != (year, m, d, h):
                raise ValueError("EnergyPlus output moved to a different hour")
            _append(solver, IDEAL, period)
    monthly = []
    for i, (period, reported) in enumerate(zip(data, months, strict=True), 1):
        if reported["month"] != str(i):
            raise ValueError("Unexpected month in MOOSAS output")
        row = dict(month=i, hours=len(period[INPUTS[0]]))
        for k in fields:
            row[k] = fsum(period[k])
            if k in INPUTS:
                _check(row[k], float(reported[k]))
        monthly.append(row)
    totals = {k: fsum(row[k] for row in monthly) for k in fields}
    for k in INPUTS:
        _check(totals[k], thermal["annual"][k])
    if engine:
        for k in IDEAL:
            _check(totals[k], engine["ideal_loads_thermal_kwh"][k.removesuffix("_kwh")])
    return dict(monthly=monthly, totals=totals)
