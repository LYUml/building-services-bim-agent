"""MOOSAS SketchUp daylight scale, translated to return portable sRGB bytes.

Copyright (c) 2026 Moosas contributors. MIT, see palette.LICENSE.
Original result_color, revision, checksums and changes in palette.json.
"""

from math import isfinite


def colour(value, maximum):
    if not (isfinite(value) and isfinite(maximum) and maximum > 0):
        raise ValueError("Expected a finite reading and a positive display maximum")
    ratio = min(1.0, max(0.0, value / maximum))
    if ratio < 0.5:
        return 40, int(100 + ratio * 260), int(220 - ratio * 340)
    return int((ratio - 0.5) * 440), int(230 - (ratio - 0.5) * 300), 50
