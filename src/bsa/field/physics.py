"""Hourly 5R1C core and SI moist-air properties. See upstream.json and both licenses.

RC_BuildingSimulator, Copyright (c) 2016 Architecture and Building Systems.
Research attribution: Department of Architecture and Building Systems, ETH Zürich.
PsychroLib, Copyright (c) 2018-2020 The PsychroLib Contributors.
"""

import math

TRIPLE_POINT_WATER_SI = 0.01
MIN_HUM_RATIO = 1e-7


def GetHumRatioFromVapPres(VapPres: float, Pressure: float) -> float:
    if not math.isfinite(Pressure) or not 0 <= VapPres < Pressure:
        raise ValueError("Invalid partial or absolute pressure")
    if VapPres < 0:
        raise ValueError(
            "Partial pressure of water vapor in moist air cannot be negative"
        )
    HumRatio = 0.621945 * VapPres / (Pressure - VapPres)
    return max(HumRatio, MIN_HUM_RATIO)


def GetSatVapPres(TDryBulb: float) -> float:
    if TDryBulb < -100 or TDryBulb > 200:
        raise ValueError("Dry bulb temperature must be in range [-100, 200]°C")
    T = TDryBulb + 273.15
    if TDryBulb <= TRIPLE_POINT_WATER_SI:
        LnPws = (
            -5674.5359 / T
            + 6.3925247
            - 0.009677843 * T
            + 6.2215701e-07 * T**2
            + 2.0747825e-09 * math.pow(T, 3)
            - 9.484024e-13 * math.pow(T, 4)
            + 4.1635019 * math.log(T)
        )
    else:
        LnPws = (
            -5800.2206 / T
            + 1.3914993
            - 0.048640239 * T
            + 4.1764768e-05 * T**2
            - 1.4452093e-08 * math.pow(T, 3)
            + 6.5459673 * math.log(T)
        )
    SatVapPres = math.exp(LnPws)
    return SatVapPres


def GetHumRatioFromTWetBulb(TDryBulb: float, TWetBulb: float, Pressure: float) -> float:
    """SI wet-bulb balance adapted from PsychroLib, including the ice branch."""
    if not -100 <= TWetBulb <= TDryBulb <= 200:
        raise ValueError("Check dry and wet bulb temperatures")
    Wsstar = GetHumRatioFromVapPres(GetSatVapPres(TWetBulb), Pressure)
    if TWetBulb >= 0:
        HumRatio = (
            (2501.0 - 2.326 * TWetBulb) * Wsstar - 1.006 * (TDryBulb - TWetBulb)
        ) / (2501.0 + 1.86 * TDryBulb - 4.186 * TWetBulb)
    else:
        HumRatio = (
            (2830.0 - 0.24 * TWetBulb) * Wsstar - 1.006 * (TDryBulb - TWetBulb)
        ) / (2830.0 + 1.86 * TDryBulb - 2.1 * TWetBulb)
    return max(HumRatio, MIN_HUM_RATIO)


def GetTWetBulbFromTDewPoint(
    TDryBulb: float, TDewPoint: float, Pressure: float
) -> float:
    """PsychroLib SI bisection using the supplied dew point as the lower bound."""
    if not -100 <= TDewPoint <= TDryBulb <= 200:
        raise ValueError("Check dry bulb and dew point temperatures")
    if not math.isfinite(Pressure) or Pressure <= GetSatVapPres(TDryBulb):
        raise ValueError("Check station pressure")
    HumRatio = GetHumRatioFromVapPres(GetSatVapPres(TDewPoint), Pressure)
    lo, hi = TDewPoint, TDryBulb
    for _ in range(100):
        wet = (lo + hi) / 2
        if hi - lo <= 0.00001:
            return wet
        if GetHumRatioFromTWetBulb(TDryBulb, wet, Pressure) > HumRatio:
            hi = wet
        else:
            lo = wet
    raise ValueError("Wet bulb did not converge")


def GetMoistAirEnthalpy(TDryBulb: float, HumRatio: float) -> float:
    if HumRatio < 0:
        raise ValueError("Humidity ratio is negative")
    BoundedHumRatio = max(HumRatio, MIN_HUM_RATIO)
    MoistAirEnthalpy = (
        1.006 * TDryBulb + BoundedHumRatio * (2501.0 + 1.86 * TDryBulb)
    ) * 1000
    return MoistAirEnthalpy


def GetMoistAirVolume(TDryBulb: float, HumRatio: float, Pressure: float) -> float:
    """SI branch of PsychroLib, cubic metres per kg dry air."""
    if not (
        math.isfinite(Pressure)
        and Pressure > 0
        and math.isfinite(TDryBulb)
        and TDryBulb > -273.15
    ):
        raise ValueError("Check absolute pressure and temperature")
    if not math.isfinite(HumRatio) or HumRatio < 0:
        raise ValueError("Invalid humidity ratio")
    BoundedHumRatio = max(HumRatio, MIN_HUM_RATIO)
    return 287.042 * (TDryBulb + 273.15) * (1 + 1.607858 * BoundedHumRatio) / Pressure


def GetTDryBulbFromEnthalpyAndHumRatio(
    MoistAirEnthalpy: float, HumRatio: float
) -> float:
    if (
        not math.isfinite(MoistAirEnthalpy)
        or not math.isfinite(HumRatio)
        or HumRatio < 0
    ):
        raise ValueError("Invalid moist air state")
    BoundedHumRatio = max(HumRatio, MIN_HUM_RATIO)
    return (MoistAirEnthalpy / 1000.0 - 2501.0 * BoundedHumRatio) / (
        1.006 + 1.86 * BoundedHumRatio
    )


def GetHumRatioFromEnthalpyAndTDryBulb(
    MoistAirEnthalpy: float, TDryBulb: float
) -> float:
    if (
        not math.isfinite(MoistAirEnthalpy)
        or not math.isfinite(TDryBulb)
        or TDryBulb <= -273.15
    ):
        raise ValueError("Invalid moist air state")
    HumRatio = (MoistAirEnthalpy / 1000.0 - 1.006 * TDryBulb) / (
        2501.0 + 1.86 * TDryBulb
    )
    return max(HumRatio, MIN_HUM_RATIO)


class Zone:
    def __init__(self, area, inside, mass_j_k, opaque, windows, air):
        if min(area, inside, mass_j_k, air) <= 0 or min(opaque, windows) < 0:
            raise ValueError("Nonphysical zone inputs")
        self.mass_area = 2.5 * area
        self.A_t = inside
        self.c_m = mass_j_k
        self.h_tr_em = opaque
        self.h_tr_w = windows
        self.h_tr_is = 3.45 * inside
        self.h_tr_ms = 9.1 * self.mass_area
        self.h_ve_adj = air

    def step(self, prev, out, gains, sun, demand):
        self.calc_heat_flow(out, gains, sun, demand)
        self.calc_phi_m_tot(out)
        self.calc_t_m_next(prev)
        self.calc_t_m(prev)
        self.calc_t_s(out)
        self.calc_t_air(out)
        return self.t_air

    @property
    def h_tr_1(self):
        return 1.0 / (1.0 / self.h_ve_adj + 1.0 / self.h_tr_is)

    @property
    def h_tr_2(self):
        return self.h_tr_1 + self.h_tr_w

    @property
    def h_tr_3(self):
        return 1.0 / (1.0 / self.h_tr_2 + 1.0 / self.h_tr_ms)

    def calc_energy_demand_unrestricted(
        self, energy_floorAx10, t_air_set, t_air_0, t_air_10
    ):
        self.energy_demand_unrestricted = (
            energy_floorAx10 * (t_air_set - t_air_0) / (t_air_10 - t_air_0)
        )

    def calc_heat_flow(self, t_out, internal_gains, solar_gains, energy_demand):
        self.phi_ia = 0.5 * internal_gains
        self.phi_st = (
            1 - self.mass_area / self.A_t - self.h_tr_w / (9.1 * self.A_t)
        ) * (0.5 * internal_gains + solar_gains)
        self.phi_m = self.mass_area / self.A_t * (0.5 * internal_gains + solar_gains)
        self.phi_ia += energy_demand

    def calc_t_m_next(self, t_m_prev):
        self.t_m_next = (
            t_m_prev * (self.c_m / 3600.0 - 0.5 * (self.h_tr_3 + self.h_tr_em))
            + self.phi_m_tot
        ) / (self.c_m / 3600.0 + 0.5 * (self.h_tr_3 + self.h_tr_em))

    def calc_phi_m_tot(self, t_out):
        t_supply = t_out
        self.phi_m_tot = (
            self.phi_m
            + self.h_tr_em * t_out
            + self.h_tr_3
            * (
                self.phi_st
                + self.h_tr_w * t_out
                + self.h_tr_1 * (self.phi_ia / self.h_ve_adj + t_supply)
            )
            / self.h_tr_2
        )

    def calc_t_m(self, t_m_prev):
        self.t_m = (self.t_m_next + t_m_prev) / 2.0

    def calc_t_s(self, t_out):
        t_supply = t_out
        self.t_s = (
            self.h_tr_ms * self.t_m
            + self.phi_st
            + self.h_tr_w * t_out
            + self.h_tr_1 * (t_supply + self.phi_ia / self.h_ve_adj)
        ) / (self.h_tr_ms + self.h_tr_w + self.h_tr_1)

    def calc_t_air(self, t_out):
        t_supply = t_out
        self.t_air = (
            self.h_tr_is * self.t_s + self.h_ve_adj * t_supply + self.phi_ia
        ) / (self.h_tr_is + self.h_ve_adj)
