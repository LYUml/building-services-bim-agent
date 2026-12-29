"""Read EPW metadata and reject incomplete or reordered weather before a run."""

import calendar
import csv
import math
from itertools import islice


def inspect(path):
    try:
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = csv.reader(f)
            site, ground = location(rows)
            if ground[0] != "GROUND TEMPERATURES" or int(ground[1]) < 1:
                raise ValueError("Missing EPW location or monthly ground temperatures")
            monthly = [float(t) for t in ground[6:18]]
            if (
                not math.isfinite(float(ground[2]))
                or len(monthly) != 12
                or not all(-90 <= t <= 80 for t in monthly)
                or not float(ground[2]) > 0
            ):
                raise ValueError("Invalid EPW ground temperatures")
            for month in range(1, 13):
                for day in range(1, calendar.monthrange(2001, month)[1] + 1):
                    for hour in range(1, 25):
                        row = next(rows)
                        if len(row) < 35 or tuple(map(int, row[1:4])) != (month, day, hour):
                            raise ValueError("EPW requires a contiguous non-leap year in local standard time")
                        for i, low, high in (
                            (6, -90, 70),
                            (7, -100, 70),
                            (9, 31000, 120000),
                            (12, 0, 9998),
                            (13, 0, 9998),
                            (14, 0, 9998),
                            (15, 0, 9998),
                            (21, 0, 100),
                        ):
                            if not low <= float(row[i]) <= high:
                                raise ValueError(
                                    f"EPW missing or invalid value at {month}/{day} hour {hour}, field {i + 1}"
                                )
            if any(row for row in rows):
                raise ValueError("EPW must have exactly 8760 hours")
    except (IndexError, StopIteration, csv.Error) as exc:
        raise ValueError("Incomplete EPW. Expected 8760 hours and eight headers") from exc
    return dict(**site, first_depth_m=float(ground[2]), first_depth_ground_c=monthly)


def location(rows):
    header = list(islice(rows, 8))
    if header[7][0] != "DATA PERIODS" or int(header[7][1]) != 1 or int(header[7][2]) != 1:
        raise ValueError("Expected one EPW period with one record per hour")
    place = header[0]
    if place[0] != "LOCATION":
        raise ValueError("Missing EPW location")
    lat, lon, offset, height = map(float, place[6:10])
    if not (-90 <= lat <= 90 and -180 <= lon <= 180 and -12 <= offset <= 14 and -500 <= height <= 9000):
        raise ValueError("Invalid EPW location")
    return dict(
        station=place[5],
        city=place[1],
        latitude=lat,
        longitude=lon,
        utc_offset_hours=offset,
        elevation_m=height,
        hours=8760,
    ), header[3]
