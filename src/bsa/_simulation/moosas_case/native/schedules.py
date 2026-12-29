"""Self-contained, non-leap schedules for the annual ideal-loads case."""

from datetime import date, timedelta
from math import isfinite

FIRST = date(2006, 1, 1)  # Pinned exporter uses a Sunday-start, non-leap calendar.


def _add(idf, kind, values):
    obj = idf.newidfobject("SCHEDULE:" + kind)
    names = obj.fieldnames[1 : len(values) + 1]
    if len(names) != len(values):
        raise ValueError("Schedule exceeds supported IDD fields")
    for field, value in zip(names, values):
        setattr(obj, field, value)


def calendar(values):
    """Yield successive week patterns, merging adjacent identical weeks."""
    if len(values) != 8760 or not all(map(isfinite, values)):
        raise ValueError("Expected 8760 finite hourly schedule values")
    days = [tuple(map(float, values[i : i + 24])) for i in range(0, len(values), 24)]
    periods = []
    for i in range(0, 365, 7):
        week = days[i : i + 7]
        if len(week) < 7:
            week += list(periods[-1][0][len(week) :])
        end = FIRST + timedelta(days=min(i + 6, 364))
        if periods and periods[-1][0] == week:
            periods[-1][2] = end
        else:
            periods.append([week, FIRST + timedelta(days=i), end])
    return periods


class Writer:
    def __init__(self, idf):
        self.idf = idf
        (period,) = idf.idfobjects["RUNPERIOD"]
        if (int(period.Begin_Year), int(period.End_Year), period.Day_of_Week_for_Start_Day.lower()) != (
            2006,
            2006,
            "sunday",
        ):
            raise ValueError("Unexpected IDF calendar")

    def schedule(self, name, values, limits="Fraction"):
        name = "BSA " + name
        days = {}
        weeks = {}
        blocks = [name, limits]
        for week, start, end in calendar(values):
            names = []
            for day in week:
                if day not in days:
                    days[day] = f"{name} Day {len(days) + 1}"
                    _add(self.idf, "DAY:HOURLY", [days[day], limits, *day])
                names.append(days[day])
            key = tuple(names)
            if key not in weeks:
                weeks[key] = f"{name} Week {len(weeks) + 1}"
                # Weather holidays and design days are disabled in this annual job.
                _add(self.idf, "WEEK:DAILY", [weeks[key], *names, *([names[0]] * 5)])
            blocks.extend((weeks[key], start.month, start.day, end.month, end.day))
        _add(self.idf, "YEAR", blocks)
        return name

    def fractional(self, name, values):
        peak = float(max(values))
        if min(values) < -1e-8 or peak <= 0:
            raise ValueError("Expected nonnegative loads with a nonzero peak")
        return self.schedule(name, [max(0, float(v) / peak) for v in values]), peak
