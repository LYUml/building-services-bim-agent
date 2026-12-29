"""Hourly single-zone energy. Keep the engine's COP conversions explicit."""

import calendar
import csv

import numpy as np
from MoosasPy.simulation.energy import EnergyRunner

COLUMNS = ("cooling_input_kwh", "heating_input_kwh", "lighting_kwh", "equipment_kwh")


def _surfaces(zone, geometry):
    areas = {}
    windows = {}
    rows = []
    for f in zone.surfaces:
        if f.boundary_condition != ("ground" if f.role == "floor" else "outdoors"):
            raise ValueError("Unexpected thermal exposure")
        areas[f.role] = areas.get(f.role, 0) + float(f.area_m2)
        if f.role == "window":
            windows[f.source_element_id] = float(f.area_m2)
        rows.append(
            dict(
                uid=f.source_element_id,
                role=f.role,
                area_m2=float(f.area_m2),
                normal=list(map(float, f.normal)),
                boundary=f.boundary_condition,
            )
        )
    glass = geometry["openings"]
    if windows.keys() != glass.keys() or any(abs(a - glass[k]["area_m2"]) > 1e-6 for k, a in windows.items()):
        raise ValueError("Thermal glazing area differs from geometry")
    wall = geometry["perimeter_m"] * geometry["height_m"] - sum(windows.values())
    expected = dict(
        floor=geometry["area_m2"], roof=geometry["area_m2"], wall=wall, window=sum(windows.values())
    )
    if areas.keys() != expected.keys() or any(abs(a - expected[k]) > 1e-6 for k, a in areas.items()):
        raise ValueError("Thermal envelope areas fail the net opening check")
    return sorted(rows, key=lambda f: f["uid"])


def run(model, weather, geometry, output):
    result = EnergyRunner(
        model,
        weather,
        # The only accepted scenario declares a ground-contact floor. Keep its project datum.
        ground_level_m=geometry["floor_m"],
        temporal_scale="hourly",
        spatial_scale="zone",
        timeout_seconds=65,
    ).run()
    (zone,) = result.request.zones
    (energy,) = result.zone_hourly_energy_kwh
    (temp,) = result.zone_temperature_c
    if tuple(result.hour_of_year) != tuple(range(8760)) or energy.shape != (8760, 4) or temp.shape != (8760,):
        raise ValueError("Expected one year of hourly energy and zone temperatures")
    if (
        not np.isfinite(energy).all()
        or not np.isfinite(temp).all()
        or np.min(energy) < -1e-8
        or abs(zone.volume_m3 - geometry["volume_m3"]) > 1e-6
        or abs(zone.area_m2 - geometry["area_m2"]) > 1e-6
    ):
        raise ValueError("Invalid MOOSAS energy or zone geometry")
    totals = energy.sum(axis=0)
    if not np.allclose(totals, result.zone_results[0].energy_kwh, rtol=1e-9, atol=1e-8):
        raise ValueError("Native hourly and annual energy differ")
    with (output / "hourly.csv").open("x", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow(("hour_ending", "zone_c", *COLUMNS))
        writer.writerows((i + 1, float(temp[i]), *map(float, row)) for i, row in enumerate(energy))
    with (output / "monthly.csv").open("x", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow(("month", *COLUMNS))
        start = 0
        for month in range(1, 13):
            end = start + 24 * calendar.monthrange(2001, month)[1]
            writer.writerow((month, *map(float, energy[start:end].sum(axis=0))))
            start = end
    return zone, dict(
        hours=len(temp),
        annual=dict(zip(COLUMNS, map(float, totals))),
        heating_cop=float(zone.heating_cop),
        cooling_cop=float(zone.cooling_cop),
        latent_enabled=bool(result.request.latent_enabled),
        max_balance_residual_w=float(result.max_balance_residual_w),
        surfaces=_surfaces(zone, geometry),
        warnings=list(result.warnings),
    )
