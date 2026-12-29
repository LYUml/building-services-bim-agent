"""Apply unchanged engineering audits to one native SQL snapshot."""

import math

from .. import annual_energy, thermal_hvac, thermal_operation, thermal_windows


def annual(snapshot, project, geometry):
    building = project["building"]
    year = project["calendar_year"]
    solver = project["solver"]
    report, hourly = annual_energy.extract(
        snapshot,
        year,
        building["baseline_lighting_w_m2"],
        geometry["floor_area_m2"],
        solver,
        project["targets"],
        geometry,
        building["operation"],
        building["hvac"],
    )
    report["operation"], operation = thermal_operation.extract(
        snapshot, building["operation"], geometry, year, solver
    )
    report["hvac"] = thermal_hvac.extract(snapshot, building["hvac"], geometry, year, solver)
    if "windows" in building:
        report["windows"], _ = thermal_windows.extract(snapshot, geometry["window_audit"], year, solver)
    for group in ("operation", "hvac", "windows"):
        if group in report:
            report["checks"].update(report[group]["checks"])
    errors = [name for name, ok in report["checks"].items() if name != "zone_unmet_time_target" and not ok]
    if errors:
        raise ValueError("Annual simulation failed numerical checks: " + ", ".join(errors))
    report["calculated_checks_pass"] = all(report["checks"].values())
    return report, hourly, operation


def series(snapshot, year, name, unit, expected_keys):
    """Collect full native hourly series for each expected key once."""
    series = {key: [] for key in expected_keys}
    calendar = list(annual_energy.calendar_hours(year))
    for _, key, units, freq, y, m, d, h, minute, interval, value in snapshot.rows({name}):
        if (
            key not in series
            or units != unit
            or freq != "Hourly"
            or y != year
            or minute != 0
            or interval != 60
            or not math.isfinite(value)
            or (unit != "C" and value < 0)
        ):
            raise ValueError("Unexpected key, unit or timestamp for " + name)
        values = series[key]
        if len(values) >= len(calendar) or (m, d, h) != calendar[len(values)]:
            raise ValueError("Duplicate or out-of-order hourly value for " + name)
        values.append(value)
    if not series or any(len(values) != len(calendar) for values in series.values()):
        raise ValueError("Incomplete reporting year for " + name)
    return series
