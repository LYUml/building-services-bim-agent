"""Screen chart heating in W against indoor dry bulb and outdoor wet bulb in C."""

import math
from bisect import bisect_left
from functools import lru_cache

from . import catalogue as rating
from .temperatures import sizing_heat

METHOD = "minimum_coincident_epw"


# Heating TC, kW converted to W. Source edition, page and exact pair in
# rating.POINTS, document fingerprints in rating.SOURCES. No PI values.
INDOOR_DB = (20, 22, 24, 25)
OUTDOOR_WB = (-15, -10, -5, 0, 6)
NET = {
    "4D133740": (
        (1400, 1700, 2000, 2300, 3200),
        (1360, 1660, 1960, 2260, 3160),
        (1320, 1620, 1920, 2220, 3110),
        (1300, 1600, 1900, 2200, 3090),
    ),
    "4D133725": (
        (1750, 2120, 2500, 2870, 4000),
        (1700, 2070, 2450, 2820, 3940),
        (1650, 2030, 2400, 2780, 3890),
        (1630, 2010, 2380, 2760, 3860),
    ),
    "3D110080C": (
        (2530, 3070, 3620, 4160, 5800),
        (2460, 3010, 3550, 4100, 5720),
        (2400, 2940, 3490, 4030, 5640),
        (2360, 2910, 3450, 4000, 5600),
    ),
    "3D110081C": (
        (3180, 3870, 4550, 5230, 7000),
        (3100, 3780, 4470, 5150, 6900),
        (3020, 3700, 4380, 5070, 6810),
        (2970, 3660, 4340, 5030, 6760),
    ),
}
# A non-serializable identity used only while replaying a sealed historical
# installation, before running a new selection against the current brief.
PRIOR_NOMINAL = object()


def _number(x):
    return type(x) in (int, float) and math.isfinite(x)


def validate(b):
    cfg = b.get("split") or {}
    if "winter_duty" not in cfg:
        return
    v = cfg["winter_duty"]
    weather = isinstance(v, dict) and v.get("method") == METHOD
    if (
        not isinstance(v, dict)
        or set(v) != {"basis", "source", "method" if weather else "wet_bulb_c"}
        or v["basis"] not in ("assumption", "project")
        or not isinstance(v["source"], str)
        or not v["source"].strip()
        or not v["source"].isprintable()
        or len(v["source"]) > 200
        or not _number(b["loads"].get("cold_c"))
        or (weather and v["basis"] != "assumption")
        or (
            not weather
            and (not _number(v["wet_bulb_c"]) or not -273.15 < v["wet_bulb_c"] <= b["loads"]["cold_c"])
        )
    ):
        raise ValueError(
            "Specify the source, basis and coincident winter wet bulb at or below the outdoor dry bulb"
        )


def _line(x, grid, values):
    j = max(1, bisect_left(grid, x))
    return values[j - 1] + (values[j] - values[j - 1]) * ((x - grid[j - 1]) / (grid[j] - grid[j - 1]))


@lru_cache(maxsize=1024)
def net(chart, db, wb):
    if not (INDOOR_DB[0] <= db <= INDOOR_DB[-1] and OUTDOOR_WB[0] <= wb <= OUTDOOR_WB[-1]):
        return None
    return _line(db, INDOOR_DB, [_line(wb, OUTDOOR_WB, row) for row in NET[chart]])


def conditions(b, room=None):
    """A missing coincident WB permits rejection at the favourable edge only."""
    if not b.get("split") or PRIOR_NOMINAL in b:
        return None
    if b.get("references", {}).get("units_sha256") != rating.UK:
        return None
    validate(b)
    dry = b["loads"].get("cold_c")
    if not _number(dry) or not _number(b["loads"].get("heat_c")):
        return None
    room = room or {}
    key = room.get("zone_key", room.get("key"))
    db = sizing_heat({"key": key}, b)
    basis = b["split"].get("winter_duty")
    # The preliminary IFC scope is built without a weather file.
    wb = basis.get("wet_bulb_c", dry) if basis else dry
    return db, wb


def point(row, temperatures):
    if temperatures is None:
        return None
    ref = rating.POINTS.get(tuple(row[:2]))
    if not ref or (row[2], row[3], row[5]) != ref[:3] or row[4] != NET[ref[8]][0][-1]:
        raise ValueError("Pair, selection duty or high airflow differs from the cited winter catalogue")
    return net(ref[8], *temperatures)


def shortfall(b, zone, previous, load):
    old = (previous["indoor"], previous["outdoor"])
    row = next((d for d in b["devices"] if tuple(d[:2]) == old), None)
    if row:
        tc = point(row, conditions(b, zone))
        need = load["heating_w"] * b["loads"]["margin"]
        if tc is not None and tc < need <= row[4]:
            return f"{old[0]} winter shortfall {need - tc:.1f} W per pair at chart conditions"
    return None
