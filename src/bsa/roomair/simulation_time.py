"""Common non-leap reference calendar for EPW rows and end-labelled SQL hours."""

from datetime import date, timedelta

DETAIL = "HVAC System Timestep"


def hour_endings():
    """Yield year, month, day and end-of-hour index (1 to 24)."""
    for n in range(365):
        day = date(2025, 1, 1) + timedelta(days=n)
        for hour in range(1, 25):
            yield day.year, day.month, day.day, hour


def zone_steps(b):
    """Minute steps for new named IFC studies. Keep historical inputs replayable."""
    default = 60 if "scope" in b.get("ifc", {}) else 4
    count = b.get("simulation", {}).get("zone_timesteps_per_hour", default)
    if type(count) is not int or count <= 0 or count > 60 or 60 % count:
        raise ValueError("EnergyPlus zone timesteps per hour must divide 60")
    return count
