"""Score only the served rooms. Keep sensitivities and failed screens visible."""

import csv
from math import fsum, isclose

from . import screens

UNITS = {
    "electricity_kwh": "kWh",
    "hvac_kwh": "kWh",
    "peak_electric_kw": "kW",
    "awake_discomfort_h": "h",
    "max_zone_unmet_h": "h",
    "min_comfort_fraction": "1",
    "min_sensitivity_fraction": "1",
    "installed_cooling_kw": "kW",
    "duct_length_m": "m",
    "min_coverage_fraction": "1",
    "min_spare_pa": "Pa",
    "warning_count": "count",
}


def _record(room, row, zone):
    c, s = zone["comfort"], zone["sensitivity"]
    return dict(
        zone=room["key"],
        floor=room["floor"],
        room_id=room["id"],
        use=room["kind"],
        net_m2=room["net_area_m2"],
        energyplus_m2=zone["energyplus_m2"],
        thermal_polygon_m2=room["sim_area_m2"],
        height_m=room["h"],
        indoor=row["indoor"],
        outdoor=row["outdoor"],
        required_cooling_w=row["required_w"]["cooling_w"],
        rated_cooling_w=row["rated_w"]["cooling_w"],
        required_heating_w=row["required_w"]["heating_w"],
        rated_heating_w=row["rated_w"]["heating_w"],
        supply_l_s=row["q_lps"],
        duct_m=row["duct_m"],
        external_pa=row["external_pa"],
        spare_pa=row["spare_pa"],
        coverage_fraction=row["coverage"],
        throw_ratio=row["throw_ratio"],
        geometry_pass=row["geometry_screen"],
        capacity_pass=row["capacity_pass"],
        heat_c=zone["heat_c"],
        cool_c=zone["cool_c"],
        heating_thermal_kwh=zone["heating_thermal_kwh"],
        cooling_thermal_kwh=zone["cooling_thermal_kwh"],
        unmet_heating_h=zone["unmet_heating_h"],
        unmet_cooling_h=zone["unmet_cooling_h"],
        awake_h=c["hours"],
        comfort_fraction=c["fraction"],
        comfort_unavailable_h=c["unavailable_hours"],
        outside_or_unavailable_h=c["hours"] - c["inside_hours"],
        comfort_status=c["status"],
        sensitivity_fraction=s["fraction"],
        sensitivity_status=s["status"],
        awake_rh_outside_30_70_h=zone["awake_rh_outside_30_70_h"],
    )


def _failures(room, row, zone):
    return screens.failures(
        room["key"],
        row,
        additional=(
            ("annual unmet time", zone["unmet_pass"]),
            ("awake thermal comfort", zone["comfort"]["status"] == "pass"),
        ),
    )


def _cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_csv(path, records):
    with path.open("x", encoding="utf8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(records[0].keys())
        for r in records:
            writer.writerow([_cell(v) for v in r.values()])


def score(rooms, plan, annual, warning_policy):
    case = annual["base"]
    scope = plan["scope"]
    if set(case["zones"]) != {r["key"] for r in rooms} or not isclose(
        scope["thermal_polygon_m2"], case["area_m2"], rel_tol=1e-5, abs_tol=1e-4
    ):
        raise ValueError("Unexpected annual room scope or area")
    records = []
    failures = []
    taps = {}
    for r, row in zip(rooms, plan["rooms"], strict=True):
        k = r["key"]
        if k != row["key"] or row["room"] != r["id"]:
            raise ValueError("Installation and thermal zone identities differ")
        zone = case["zones"][k]
        records.append(_record(r, row, zone))
        failures.extend(_failures(r, row, zone))
        missed = screens.other_speeds(row)
        if missed:
            taps[k] = missed
    if "outdoor_air" in case:
        from ..intake.measure import records_with_intake

        records_with_intake(records, plan["rooms"], case)
    warnings = case["warnings"]
    if warning_policy == "require_valid_coil_ranges":
        for warning in warnings:
            if "coil:" in warning.lower() and "out of range" in warning.lower():
                failures.append("Equipment outside the simulated coil range. " + warning)
    metrics = dict(
        warning_count=float(len(warnings)),
        electricity_kwh=case["total_kwh"],
        hvac_kwh=case["hvac_kwh"],
        peak_electric_kw=case["peak_hour_kw"],
        awake_discomfort_h=float(sum(r["outside_or_unavailable_h"] for r in records)),
        max_zone_unmet_h=max(r["unmet_heating_h"] + r["unmet_cooling_h"] for r in records),
        installed_cooling_kw=fsum(r["rated_cooling_w"] for r in records) / 1000,
        duct_length_m=fsum(r["duct_m"] for r in records),
        min_comfort_fraction=min(r["comfort_fraction"] for r in records),
        min_sensitivity_fraction=min(r["sensitivity_fraction"] for r in records),
        min_coverage_fraction=min(r["coverage_fraction"] for r in records),
        min_spare_pa=min(r["spare_pa"] for r in records),
    )
    details = dict(
        scope=dict(**scope, energyplus_m2=case["area_m2"]),
        hours=case["hours"],
        awake_room_hours=sum(r["awake_h"] for r in records),
        unavailable_room_hours=sum(r["comfort_unavailable_h"] for r in records),
        alternate_speed_review_l_s=taps,
        warnings=case["warnings"],
        primary_pass=[r["zone"] for r in records if r["comfort_status"] == "pass"],
        sensitivity_review=[r["zone"] for r in records if r["sensitivity_status"] != "pass"],
        setpoints_verified=True,
        design_accepted=False,
    )
    products = {r["key"]: r["product_screen"] for r in plan["rooms"] if "product_screen" in r}
    if products:
        details["product_screens"] = products
    if "outdoor_air" in case:
        metrics["ventilation_fan_kwh"] = case["outdoor_air"]["ventilation_fan_kwh"]
        details["outdoor_air"] = case["outdoor_air"]
    return dict(metrics=metrics, failures=failures, details=details), records
