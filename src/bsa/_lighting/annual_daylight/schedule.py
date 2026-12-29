"""Study-specific thresholds and a transparent non-leap local-standard calendar."""

from datetime import datetime, timedelta

from ..readback.model import identifier, number

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
HOURS = 8760
START = datetime(2001, 1, 1, 0, 30)


def clock(index):
    return START + timedelta(hours=index)


def mask(week):
    if not isinstance(week, dict) or week.keys() != set(DAYS):
        raise ValueError("Specify an occupancy mask for each day from mon to sun")
    daily = []
    for key in DAYS:
        row = week[key]
        if not isinstance(row, str) or len(row) != 24 or set(row) - {"0", "1"}:
            raise ValueError("Use 24 occupancy flags per day, starting at local midnight")
        daily.extend(c == "1" for c in row)
    if not any(daily):
        raise ValueError("At least one occupied hour is required")
    return tuple(daily[i % len(daily)] for i in range(HOURS))


def validate(settings):
    fields = {
        "schema",
        "profile",
        "basis",
        "occupancy",
        "thresholds",
        "coarse_spacing_m",
        "workplane_height_m",
        "max_grid_difference",
    }
    if (
        not isinstance(settings, dict)
        or settings.keys() != fields
        or settings["schema"] != "bsa.daylight-year/1"
    ):
        raise ValueError("Expected a bsa.daylight-year/1 study settings document")
    identifier(settings["basis"], "assumptions")
    identifier(settings["profile"], "annual daylight profile")
    if not 0.1 <= number(settings["coarse_spacing_m"]) <= 2:
        raise ValueError("Choose a coarse spacing from 0.1 to 2 metres")
    number(settings["workplane_height_m"], positive=True)
    if not 0 < number(settings["max_grid_difference"]) < 1:
        raise ValueError("Give an absolute grid tolerance as a fraction between zero and one")
    occupied = mask(settings["occupancy"])
    cut = settings["thresholds"]
    required = {
        "da_threshold_lux",
        "required_time_fraction",
        "udi_lower_lux",
        "udi_upper_lux",
        "ase_threshold_lux",
        "ase_hours",
    }
    if not isinstance(cut, dict) or cut.keys() != required:
        raise ValueError("Specify all daylight thresholds")
    for value in cut.values():
        number(value)
    if not (
        0 < cut["required_time_fraction"] <= 1
        and 0 <= cut["udi_lower_lux"] < cut["udi_upper_lux"]
        and cut["ase_threshold_lux"] > 0
        and cut["da_threshold_lux"] > 0
        and type(cut["ase_hours"]) is int
        and 0 <= cut["ase_hours"] < sum(occupied)
    ):
        raise ValueError("Invalid daylight thresholds or exposure duration for this occupancy")
    return occupied
