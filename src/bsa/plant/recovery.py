"""Counterflow branch adapted from ht.hx.effectiveness_from_NTU.
Copyright (C) 2016, Caleb Bell. MIT, see ht.LICENSE and upstream.json.
"""

from math import exp, isfinite


def effectiveness(NTU, Cr):
    if not isfinite(NTU) or NTU < 0 or not 0 <= Cr <= 1:
        raise ValueError("Invalid exchanger transfer units or capacity ratio")
    if Cr < 1:
        return (1.0 - exp(-NTU * (1.0 - Cr))) / (1.0 - Cr * exp(-NTU * (1.0 - Cr)))
    return NTU / (1.0 + NTU)
