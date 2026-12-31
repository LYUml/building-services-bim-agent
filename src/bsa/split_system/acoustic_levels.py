"""Sound level addition and equal-duration energy means in dB.

Adapted from Acoustic Toolbox, acoustic_toolbox/decibel.py (BSD-3-Clause, 2024).
See upstream.json and the bundled licence.
"""

import numpy as np


def dbsum(levels, axis=None):
    levels = np.asarray(levels, dtype=float)
    if not levels.size or not np.isfinite(levels).all():
        raise ValueError("Missing or invalid levels")
    peak = levels.max(axis=axis, keepdims=True)
    return np.squeeze(peak, axis=axis) + 10.0 * np.log10(
        (10.0 ** ((levels - peak) / 10.0)).sum(axis=axis)
    )


def dbmean(levels):
    """Energy mean of equal-duration sound samples, not source addition."""
    levels = np.asarray(levels, dtype=float)
    if not levels.size or not np.isfinite(levels).all():
        raise ValueError("Missing or invalid levels")
    peak = levels.max()
    return float(peak + 10.0 * np.log10((10.0 ** ((levels - peak) / 10)).mean()))
