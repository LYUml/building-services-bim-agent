"""Interpolate within the published flow interval and convert cfm to L/s."""

import numpy as np

LPS_PER_CFM = 0.4719474432


def lookup(rows, x, col):
    if not rows[0][0] <= x <= rows[-1][0]:
        raise ValueError("Outside manufacturer curve")
    return float(np.interp(x, [v[0] for v in rows], [v[col] for v in rows]))
