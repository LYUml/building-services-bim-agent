"""Build a numeric WEA with EPW coordinates and local hourly midpoints."""

import csv
import re
from datetime import datetime

from ..annual_daylight.schedule import HOURS, clock
from ..moosas_case.weather import location


def _lines(rows, site):
    # WEA uses west-positive longitude and standard meridian, in degrees.
    yield "place BSA"
    yield f"latitude {site['latitude']}"
    yield f"longitude {-site['longitude']}"
    yield f"time_zone {-15 * site['utc_offset_hours']}"
    yield f"site_elevation {site['elevation_m']}"
    yield "weather_data_file_units 1"
    minute = None
    for i in range(HOURS):
        row = next(rows, None)
        t = clock(i)
        if not row or len(row) < 35 or tuple(map(int, row[1:4])) != (t.month, t.day, t.hour + 1):
            raise ValueError(f"Expected one non-leap local EPW record at hour {i + 1}")
        if minute is None:
            minute = int(row[4])
        if int(row[4]) != minute or minute not in (0, 30, 60):
            raise ValueError("Inconsistent or unsupported EPW minute convention")
        dni, dhi = map(float, row[14:16])
        if not (0 <= dni < 9999 and 0 <= dhi < 9999):
            raise ValueError(
                f"Missing or invalid EPW direct normal or diffuse horizontal radiation at hour {i + 1}"
            )
        yield f"{t.month} {t.day} {t.hour}.500 {dni} {dhi}"
    if any(row for row in rows):
        raise ValueError("EPW requires exactly 8760 hours")
    site["minute_field"] = minute


def convert(path):
    """Restrict input to site and two radiation columns. No thermal data are required."""
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.reader(stream, strict=True)
            site, _ = location(rows)
            text = "\n".join(_lines(rows, site)) + "\n"
    except (IndexError, csv.Error) as error:
        raise ValueError("Incomplete EPW headers or solar fields") from error
    with path.with_name("weather.wea").open("xb") as dest:
        dest.write(text.encode("ascii"))
    return site


def warnings(messages, wea, occupied):
    """Bind each recognized Radiance sky warning to the corresponding local WEA row."""
    if not messages:
        return []
    rows = wea.decode("ascii").splitlines()[6:]
    alerts = []
    for message in messages:
        match = re.fullmatch(
            r"gendaymtx: warning - unusually bright at ([0-9]{1,2})[.]5 on ([0-9]{1,2})-([0-9]{1,2})", message
        )
        if not match:
            raise ValueError("Unrecognized gendaymtx diagnostic")
        hour, month, day = map(int, match.groups())
        t = datetime(2001, month, day, hour, 30)
        i = (t.timetuple().tm_yday - 1) * 24 + hour
        if len(rows) != HOURS:
            raise ValueError("Incomplete WEA for sky diagnostic")
        m, d, h, dni, dhi = map(float, rows[i].split())
        if (m, d, h) != (month, day, hour + 0.5):
            raise ValueError("Solar diagnostic time is inconsistent with the weather")
        alerts.append(
            dict(
                message=message,
                hour_index=i,
                local_midpoint=t.isoformat(),
                occupied=occupied[i],
                direct_normal_wh_m2=dni,
                diffuse_horizontal_wh_m2=dhi,
            )
        )
    return alerts
