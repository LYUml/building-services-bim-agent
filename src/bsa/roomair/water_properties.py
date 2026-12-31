"""Pure water values used by the EnergyPlus 25.2.0 emitter model.

Copyright (c) 1996-2025, The Board of Trustees of the University of Illinois,
The Regents of the University of California, through Lawrence Berkeley
National Laboratory (subject to receipt of any required approvals from the
U.S. Dept. of Energy), Oak Ridge National Laboratory, managed by UT-Battelle,
Alliance for Sustainable Energy, LLC, and other contributors. All rights reserved.
See emitter.json and ../plant/return_balance.LICENSE for attribution and changes.
"""

import numpy as np

# Pure water heat capacity in J/(kg K) at 5 K intervals from 0 to 100 C.
CP = (
    4217,
    4198,
    4191,
    4185,
    4181,
    4179,
    4180,
    4180,
    4180,
    4180,
    4181,
    4183,
    4185,
    4188,
    4192,
    4196,
    4200,
    4203,
    4208,
    4213,
    4218,
)
RHO_INIT = 983.2  # kg/m3 at the engine's 60 C hot water conversion point


def water_cp(c):
    if (
        not np.all(np.isfinite(c))
        or np.any(np.asarray(c) < 0)
        or np.any(np.asarray(c) > 100)
    ):
        raise ValueError("Water properties outside emitter model")
    return np.interp(c, np.arange(0, 101, 5), CP)
