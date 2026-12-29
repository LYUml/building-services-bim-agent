"""Apply unchanged engineering audits to one native SQL snapshot."""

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
