"""Coincident facility demand and an independent occupied temperature objective."""

import csv
from math import fsum

from .. import annual_series
from ..thermal_hvac import RATES
from . import checks, native

UNITS = {
    "electricity_kwh": "kWh",
    "occupied_discomfort_kh": "K.h",
    "peak_electric_kw": "kW",
    "max_zone_unmet_h": "h",
    "ptac_kwh": "kWh",
    "lighting_kwh": "kWh",
    "equipment_kwh": "kWh",
    "ventilation_fan_kwh": "kWh",
    "cooling_thermal_kwh": "kWh",
    "heating_thermal_kwh": "kWh",
}


def _comfort(snapshot, year, zones, band):
    air = annual_series.hourly(snapshot, year, native.TEMPERATURE, "C", zones)
    counts = annual_series.hourly(snapshot, year, "Zone People Occupant Count", "", zones)
    low, high = band
    by_zone = {}
    for key in sorted(zones):
        hours = [t for t, n in zip(air[key], counts[key]) if n > 0]
        if not hours:
            raise ValueError("No occupied hours in " + key)
        by_zone[key] = dict(
            occupied_hours=len(hours),
            minimum_c=min(hours),
            maximum_c=max(hours),
            below_band_kh=fsum(max(0, low - t) for t in hours),
            above_band_kh=fsum(max(0, t - high) for t in hours),
        )
    return by_zone, air


def _profiles(snapshot, year, hourly, operation):
    meter = annual_series.hourly(snapshot, year, native.METER, "J", [None])[None]
    equipment = [r["value"] for r in operation if r["variable"] == "Electric Equipment Electricity Rate"]
    fans = [
        r["value"] / 3600 for r in operation if r["variable"] == "Zone Ventilation Fan Electricity Energy"
    ]
    return dict(
        facility_w=[v / 3600 for v in meter],
        lighting_w=[row[RATES[2]] for row in hourly],
        ptac_w=[row[RATES[3]] for row in hourly],
        ventilation_fan_w=fans,
        equipment_w=equipment,
        cooling_thermal_w=[row[RATES[0]] for row in hourly],
        heating_thermal_w=[row[RATES[1]] for row in hourly],
    )


def _energy(series, solver):
    main = series["facility_w"]
    parts = [series[key] for key in ("lighting_w", "ptac_w", "ventilation_fan_w", "equipment_w")]
    residuals = [a - fsum(b) for a, *b in zip(main, *parts, strict=True)]
    largest = max(map(abs, residuals))
    if largest > solver["rate_tolerance_w"] or abs(fsum(residuals)) / 1000 > solver["energy_tolerance_kwh"]:
        raise ValueError("Facility meter differs from end uses")
    totals = {key.removesuffix("_w") + "_kwh": fsum(values) / 1000 for key, values in series.items()}
    totals["electricity_kwh"] = totals.pop("facility_kwh")
    totals["peak_electric_kw"] = max(main) / 1000
    return totals, largest


def _save(profile, series, air, hours):
    with profile.open("x", encoding="utf8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["month", "day", "hour_ending", *series, *[zone + "_c" for zone in sorted(air)]])
        for i, hour in enumerate(hours):
            writer.writerow(
                [
                    hour["month"],
                    hour["day"],
                    hour["hour"],
                    *(v[i] for v in series.values()),
                    *(air[z][i] for z in sorted(air)),
                ]
            )


def calculate(snapshot, project, geometry, band, *, profile=None):
    report, hours, operation = checks.annual(snapshot, project, geometry)
    year = project["calendar_year"]
    zones, air = _comfort(snapshot, year, geometry["zone_keys"], band)
    series = _profiles(snapshot, year, hours, operation)
    metrics, error = _energy(series, project["solver"])
    metrics["occupied_discomfort_kh"] = fsum(z["below_band_kh"] + z["above_band_kh"] for z in zones.values())
    unmet = report["zone_unmet"]
    metrics["max_zone_unmet_h"] = max(r["zone_hours"] for r in unmet)
    threshold = project["targets"]["maximum_zone_unmet_hours"]
    failures = [
        r["zone"] + " " + r["variable"] + " exceeds the declared time limit"
        for r in unmet
        if r["zone_hours"] > threshold
    ]
    if profile is not None:
        _save(profile, series, air, hours)
    info = dict(
        zones=zones,
        occupied_band_c=band,
        unmet=unmet,
        max_meter_gap_w=error,
        floor_area_m2=geometry["floor_area_m2"],
        hours=len(hours),
        design_accepted=False,
    )
    return dict(metrics=metrics, failures=failures, details=info), report
