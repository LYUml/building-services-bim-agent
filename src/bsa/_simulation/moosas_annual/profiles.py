"""Check timestamp, units and the two explicitly transferred electrical schedules."""

import csv
import math

from .. import annual_series
from ..moosas_case.native.outputs import HOURLY

YEAR = 2006
SCHEDULES = ("lighting_kwh", "equipment_kwh")


def read(snapshot):
    expected = {(name, key, unit, "Hourly") for _, name, key, unit in HOURLY}
    if set(snapshot.columns) != expected or len(snapshot.calendar) != 8760:
        raise ValueError("Expected seven hourly outputs for exactly one reporting year")
    result = {}
    for column, name, key, unit in HOURLY:
        values = annual_series.hourly(snapshot, YEAR, name, unit, [key])[key]
        result[column] = [v / 3600000 for v in values] if unit == "J" else values
    return result


def check_schedules(hourly, data):
    maxima = {k: max(data[k]) for k in SCHEDULES}
    largest = {k: 0.0 for k in SCHEDULES}
    with hourly.open(encoding="utf8", newline="") as f:
        for i, (record, hour) in enumerate(zip(csv.DictReader(f), range(1, 8761), strict=True)):
            if record["hour_ending"] != str(hour):
                raise ValueError("Unexpected MOOSAS hour ending")
            for k in SCHEDULES:
                value = float(record[k])
                if not math.isfinite(value) or value < 0:
                    raise ValueError("Invalid MOOSAS internal load")
                gap = abs(data[k][i] - value)
                # The IDF schedule writer rounds fractional multipliers.
                if gap > 1e-6 * max(1.0, maxima[k]):
                    raise ValueError(f"EnergyPlus schedule disagrees with MOOSAS at hour {hour} for {k}")
                largest[k] = max(largest[k], gap)
    return largest


def write(path, data):
    with path.open("x", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["year", "month", "day", "hour_ending", *data])
        for i, mdh in enumerate(annual_series.calendar_hours(YEAR)):
            w.writerow([YEAR, *mdh, *(data[k][i] for k in data)])


def summarize(data):
    temperature = data["zone_c"]
    return dict(
        hours=len(temperature),
        calendar_year=YEAR,
        zone_c=dict(
            minimum=min(temperature), maximum=max(temperature), mean=math.fsum(temperature) / len(temperature)
        ),
        electric_kwh={k.removesuffix("_kwh"): math.fsum(data[k]) for k in SCHEDULES},
        ideal_loads_thermal_kwh={
            k.removesuffix("_kwh"): math.fsum(data[k])
            for k in data
            if k.endswith(("_heating_kwh", "_cooling_kwh"))
        },
    )
