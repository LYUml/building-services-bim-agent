"""Adapted from pythermalcomfort, Federico Tartarini (c) 2019, MIT.
See comfort.LICENSE and upstream.json. Occupied, awake periods only.
"""

import numpy as np

met_to_w_m2 = 58.15


def _vote(tdb, tr, vr, rh, met, clo, wme=0.0):
    pa = rh * 10 * np.exp(16.6536 - 4030.183 / (tdb + 235))

    icl = 0.155 * clo  # thermal insulation of the clothing in M2K/W
    m = met * met_to_w_m2  # metabolic rate in W/M2
    w = wme * met_to_w_m2  # external work in W/M2
    mw = m - w  # internal heat production in the human body
    # calculation of the clothing area factor
    f_cl = (
        1 + 1.29 * icl if icl <= 0.078 else 1.05 + 0.645 * icl
    )  # ratio of surface clothed body over nude body

    # heat transfer coefficient by forced convection
    hcf = 12.1 * np.sqrt(vr)
    hc = hcf  # initialize variable
    taa = tdb + 273
    tra = tr + 273
    # initial guess for clothing surface temperature, per ISO 7730:2025 Annex D
    t_cla = taa + (35.5 - tdb) / (3.5 * (6.45 * icl + 0.1))

    p1 = icl * f_cl
    p2 = p1 * 3.96
    p3 = p1 * 100
    p4 = p1 * taa
    p5 = (308.7 - 0.028 * mw) + (p2 * (tra / 100.0) ** 4)
    xn = t_cla / 100
    xf = t_cla / 50
    eps = 0.00015

    n = 0
    while True:
        active = np.abs(xn - xf) > eps
        if not np.any(active):
            break
        xf = (xf + xn) / 2
        hcn = 2.38 * np.abs(100.0 * xf - taa) ** 0.25
        hc = np.where(active, np.maximum(hcn, hcf), hc)
        xn = np.where(active, (p5 + p4 * hc - p2 * xf**4) / (100 + p3 * hc), xn)
        n += 1
        if n > 150:
            raise ValueError("Max iterations exceeded")

    tcl = 100 * xn - 273

    # heat loss diff. through skin
    hl1 = 3.05 * 0.001 * (5733 - (6.99 * mw) - pa)
    # heat loss by sweating
    hl2 = 0.42 * (mw - met_to_w_m2) if mw > met_to_w_m2 else 0
    # latent respiration heat loss
    hl3 = 1.7 * 0.00001 * m * (5867 - pa)
    # dry respiration heat loss
    hl4 = 0.0014 * m * (34 - tdb)
    # heat loss by radiation
    hl5 = 3.96 * f_cl * (xn**4 - (tra / 100.0) ** 4)
    # heat loss by convection
    hl6 = f_cl * hc * (tcl - tdb)

    ts = 0.303 * np.exp(-0.036 * m) + 0.028
    _pmv = ts * (mw - hl1 - hl2 - hl3 - hl4 - hl5 - hl6)

    return _pmv


def pmv_ppd(tdb, tr, vr, rh, met, clo):
    """One activity/clothing period, arbitrary temperature and humidity arrays."""
    tdb, tr, vr, rh = np.broadcast_arrays(
        *[np.asarray(q, dtype=float) for q in (tdb, tr, vr, rh)]
    )
    if (
        not (0.8 <= met <= 4 and 0 <= clo <= 2)
        or not all(np.all(np.isfinite(a)) for a in (tdb, tr, vr, rh))
        or np.any((vr < 0) | (rh < 0) | (rh > 100))
    ):
        raise ValueError("Invalid comfort input")
    pa = rh * 10.0 * np.exp(16.6536 - 4030.183 / (tdb + 235.0))
    valid = (
        (tdb >= 10) & (tdb <= 30) & (tr >= 10) & (tr <= 40) & (vr <= 1) & (pa <= 2700)
    )
    pmv = _vote(np.where(valid, tdb, 23), tr, vr, rh, met, clo)
    pmv = np.where(valid & (np.abs(pmv) <= 2), pmv, np.nan)
    ppd = 100.0 - 95.0 * np.exp(-0.03353 * pmv**4.0 - 0.2179 * pmv**2.0)
    return pmv, ppd
