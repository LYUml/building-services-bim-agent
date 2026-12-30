"""Recover the load seen by each room circuit and charge its upstream loss once."""

from contextlib import closing
from datetime import date, timedelta
from math import fsum, isclose
import sqlite3

import numpy as np

ROOM_METERS = (
    ("Zone Packaged Terminal Air Conditioner Electricity Rate", " PTAC", "W"),
    ("Electric Equipment Electricity Rate", " EQUIPMENT", "W"),
    ("Lights Electricity Rate", " LIGHTS", "W"),
)
FAN = "Zone Ventilation Fan Electricity Energy"
FACILITY = "Electricity:Facility"


class Profile:
    """Quadratic current integrals for exact hourly losses at nominal voltage and common PF."""

    def __init__(self, rooms_w, data, *, hours=1):
        self.rooms = tuple(sorted(rooms_w))
        self.index = {r: i for i, r in enumerate(self.rooms)}
        values = np.asarray([rooms_w[r] for r in self.rooms], dtype=np.float64)
        if (values.ndim != 2 or not values.size or not np.all(np.isfinite(values))
                or np.min(values) < -1e-7 or not 0 < hours <= 8760):
            raise ValueError("Nonnegative room load samples and positive duration required")
        self.values = values
        self.hours = hours
        self.currents = values / (data["power_factor"] * data["supply_voltage_v"])
        self.cross = (self.currents @ self.currents.T) * (self.hours / 1000)
        self.peak_kw = {r: float(max(values[i])) / 1000 for r, i in self.index.items()}
        self.room_kwh = {r: float(np.sum(values[i])) * hours / 1000 for r, i in self.index.items()}
        self._squares = {}
        self._loads = {}
        self.facility_w = values.sum(axis=0)
        self.fan_w = np.zeros_like(self.facility_w)
        self.hour_endings = np.arange(values.shape[1]) % 24 + 1

    def gate(self, kw):
        if set(kw) != self.index.keys():
            raise ValueError("Electrical profile and room assignments differ")
        return [r + " exceeds its declared electrical kW allowance" for r, value in kw.items()
                if self.peak_kw[r] > value + 1e-8]

    def loss_kwh(self, segments):
        def value(s):
            key = tuple(s["rooms"])
            if key not in self._squares:
                ids = [self.index[r] for r in key]
                self._squares[key] = fsum(float(self.cross[i, j]) for i in ids for j in ids)
            return s["loop_ohm"] * self._squares[key]
        return fsum(value(s) for s in segments)

    def peaks(self, segments, booster_hours):
        """Hourly facility plus cable loss, partitioned by the external pump schedule."""
        power = self.facility_w.copy()
        for s in segments:
            key = tuple(s["rooms"])
            if key not in self._loads:
                ids = [self.index[r] for r in key]
                self._loads[key] = np.square(self.currents[ids].sum(axis=0))
            power += self._loads[key] * s["loop_ohm"]
        active = np.isin(self.hour_endings, booster_hours)
        return float(power[~active].max(initial=0)), float(power[active].max(initial=0))

    def replay(self, segments, *, booster_w=0, booster_hours=()):
        """Recompute directly per sample, without using the pairwise integrals."""
        loss = np.zeros(self.values.shape[1])
        for s in segments:
            total = self.currents[[self.index[r] for r in s["rooms"]]].sum(axis=0)
            if np.max(total) > s["design_a"] + 1e-6:
                raise ValueError("A modelled electrical current exceeds the design basis")
            loss += s["loop_ohm"] * np.square(total)
        use = float(loss.sum()) * self.hours / 1000
        if not isclose(use, self.loss_kwh(segments), rel_tol=1e-10, abs_tol=1e-8):
            raise ValueError("Direct feeder losses differ from the quadratic integral")
        imported = self.facility_w + loss + np.isin(self.hour_endings, booster_hours) * booster_w
        return dict(samples=loss.size, sample_hours=self.hours, room_peak_kw=self.peak_kw,
                    import_peak_kw=float(imported.max()) / 1000,
                    import_kwh=float(imported.sum()) * self.hours / 1000,
                    room_kwh=self.room_kwh, peak_loss_w=float(np.max(loss)), cable_loss_kwh=use)


def _series(db, ids):
    if not ids:
        raise ValueError("Empty electrical meter set")
    query = """
        SELECT d.ReportDataDictionaryIndex, t.TimeIndex, d.Value, t.Interval, t.Month, t.Day, t.Hour, t.Minute
        FROM ReportData d JOIN Time t USING(TimeIndex)
        JOIN EnvironmentPeriods p ON t.EnvironmentPeriodIndex=p.EnvironmentPeriodIndex
        WHERE p.EnvironmentType=3 AND COALESCE(t.WarmupFlag,0)=0
        AND d.ReportDataDictionaryIndex IN (""" + ",".join("?" for _ in ids) + """)
        ORDER BY d.ReportDataDictionaryIndex,t.TimeIndex
    """
    series = {}
    times = {}
    clock = []
    for key, index, value, interval, month, day, hour, minute in db.execute(query, list(ids)):
        if key == next(iter(ids)):
            clock.append((month, day, hour))
        if interval != 60 or minute != 0 or not isinstance(value, (int, float)):
            raise ValueError("Hourly numeric circuit evidence required")
        times.setdefault(key, []).append(index)
        series.setdefault(key, []).append(value)
    reference = next(iter(times.values()), [])
    hours = len(reference)
    if (hours not in (8760, 8784) or set(series) != set(ids) or len(set(reference)) != hours
            or any(t != reference or len(t) != hours for t in times.values())):
        raise ValueError("Incomplete or inconsistent annual electricity evidence")
    start = date(2000 if hours == 8784 else 2001, 1, 1)
    days = [start + timedelta(days=d) for d in range(hours // 24)]
    if clock != [(d.month, d.day, h) for d in days for h in range(1, 25)]:
        raise ValueError("Expected sequential local standard hours January to December")
    return {ids[k]: np.array(values, dtype=np.float64) for k, values in series.items()}


def annual(sql, zones, metrics, data):
    """Read actual hourly PTAC, plug and lighting loads from the same EnergyPlus trial.

    Intake fans have their own upstream connection. Their electricity stays on
    the facility meter, outside the room conductor currents. PTAC fan and coil
    submeters are constituents of the PTAC and must never be added a second time.
    """
    zone_names = {room: z.upper() for room, z in zones.items()}
    if not zones or len(set(zone_names.values())) != len(zones):
        raise ValueError("One unique thermal identity per electrical zone required")
    expected = {(FACILITY, "", "J")}
    for z in zone_names.values():
        expected.update((name, z + suffix, unit) for name, suffix, unit in ROOM_METERS)
        expected.add((FAN, z, "J"))
    uri = sql.resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        meters = {k: (name, key or "", unit) for k, name, key, unit in db.execute(
            "SELECT ReportDataDictionaryIndex,Name,KeyValue,Units FROM ReportDataDictionary "
            "WHERE ReportingFrequency='Hourly'"
        ) if name in {spec[0] for spec in expected}}
        if set(meters.values()) != expected or len(meters) != len(expected):
            raise ValueError("Unexpected electrical keys, units or meter duplicates in annual SQL")
        series = _series(db, meters)
    rooms = {r: sum(series[name, z + suffix, unit] for name, suffix, unit in ROOM_METERS)
             for r, z in zone_names.items()}
    fans = sum(series[FAN, z, "J"] for z in zone_names.values()) / 3600
    facility = series[FACILITY, "", "J"] / 3600
    if (not np.allclose(facility, fans + sum(rooms.values()), rtol=1e-8, atol=1e-5)
            or not isclose(facility.sum() / 1000, metrics["electricity_kwh"], abs_tol=1e-6)
            or not isclose(fans.sum() / 1000, metrics["ventilation_fan_kwh"], abs_tol=1e-6)
            or not isclose(facility.max() / 1000, metrics["peak_electric_kw"], abs_tol=1e-7)):
        raise ValueError("Circuit scope or facility meter failed hourly reconciliation")
    profile = Profile(rooms, data)
    profile.facility_w, profile.fan_w = facility, fans
    return profile
