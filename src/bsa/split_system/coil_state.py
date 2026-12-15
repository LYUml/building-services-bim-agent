"""Screen the two single-speed DX simulations at the engine inlet condition.

BSA uses PsychroLib SI balances. See field/upstream.json and field/psy.LICENSE.
For a wet coil only, test the catalogue bypass factor as a sensitivity if
transferring net sensible capacity would imply a supersaturated air stream.
"""

import math

from scipy.optimize import brentq

from bsa.field.physics import (
    GetHumRatioFromEnthalpyAndTDryBulb,
    GetHumRatioFromVapPres,
    GetMoistAirEnthalpy,
    GetMoistAirVolume,
    GetSatVapPres,
    GetTDryBulbFromEnthalpyAndHumRatio,
    MIN_HUM_RATIO,
)

# EnergyPlus v25.2.0 DXCoils.hh / CalcCBF, cooling single speed.
INLET_C = 26.6667
INLET_W = 0.0111847
PRESSURE = 101325.0
INLET_H = GetMoistAirEnthalpy(INLET_C, INLET_W)
TITLE = "Cooling coil state correction"


def saturated(t):
    return GetHumRatioFromVapPres(GetSatVapPres(t), PRESSURE)


def outlet(q_lps, capacity_w, shr):
    if not (
        all(math.isfinite(v) and v > 0 for v in (q_lps, capacity_w, shr)) and shr <= 1
    ):
        raise ValueError("Check gross cooling capacity, airflow and sensible ratio")
    kg_s = q_lps / 1000 / GetMoistAirVolume(INLET_C, INLET_W, PRESSURE)
    drop = capacity_w / kg_s
    h = INLET_H - drop
    w = GetHumRatioFromEnthalpyAndTDryBulb(INLET_H - (1 - shr) * drop, INLET_C)
    if not MIN_HUM_RATIO < w <= INLET_W + 1e-12:
        raise ValueError("Invalid coil moisture balance")
    t = GetTDryBulbFromEnthalpyAndHumRatio(h, w)
    dew = brentq(lambda x: saturated(x) - w, -100, INLET_C)
    if not 0 < t < INLET_C:
        raise ValueError("Outside the nonfreezing wet-coil study")
    return dict(
        outlet_c=t,
        dew_c=dew,
        dew_margin_k=t - dew,
        ratio_kg_kg=w,
        kg_dry_s=kg_s,
        enthalpy_j_kg=h,
        shr=shr,
    )


def screen(row, bypass):
    q = row["flow_lps"]
    gross = row["gross_w"]
    main = outlet(
        q,
        row["selection_total_w"],
        round(row["selection_sensible_w"] / row["selection_total_w"], 7),
    )
    if main["dew_margin_k"] <= 0:
        raise ValueError(
            "Selection coil reaches saturation. Review capacity and airflow before simulation"
        )
    test = outlet(q, gross, row["gross_shr"])
    result = dict(
        inlet_c=INLET_C,
        inlet_kg_kg=INLET_W,
        pressure_pa=PRESSURE,
        base=main,
        transfer=test,
        method="fan_heat",
        corrected=False,
    )
    if test["dew_margin_k"] > 0:
        return result
    # At constant total duty, h_out = BF*h_in + (1-BF)*h_sat(ADP).
    # The dry-air and moisture balances then fix the sensible fraction.
    if not 0 < bypass < 1:
        raise ValueError("A verified cooling bypass factor is required")
    target = (test["enthalpy_j_kg"] - bypass * INLET_H) / (1 - bypass)

    def residual(t):
        return GetMoistAirEnthalpy(t, saturated(t)) - target

    if residual(0) >= 0 or residual(INLET_C) <= 0:
        raise ValueError("No nonfreezing apparatus dew point")
    adp = brentq(residual, 0, INLET_C)
    w = (1 - bypass) * saturated(adp) + bypass * INLET_W
    h_out = test["enthalpy_j_kg"]
    shr = round((GetMoistAirEnthalpy(INLET_C, w) - h_out) / (INLET_H - h_out), 7)
    final = outlet(q, gross, shr)
    if not (
        adp < final["dew_c"] < final["outlet_c"]
        and 0.5 <= shr < 1
        and math.isclose(final["ratio_kg_kg"], w, abs_tol=1e-9)
    ):
        raise ValueError("Check corrected cooling coil state and water balance")
    result.update(
        method="constant_bypass",
        corrected=True,
        bypass_factor=bypass,
        adp_c=adp,
        applied=final,
        net_sensible_w=shr * gross - row["fan_heat_w"],
        basis="Sensitivity at the engine inlet. Retain model airflow, nearby gross total duty and catalogue bypass factor. Confirm exact performance with the manufacturer.",
    )
    return result


def rows(study):
    for k, point in study["rooms"].items():
        check = point.get("coil_state", {})
        if check.get("corrected"):
            raw, final = check["transfer"], check["applied"]
            yield [
                k,
                point["indoor"],
                f"{raw['shr']:.4f}",
                f"{raw['dew_margin_k']:+.2f}",
                f"{check['bypass_factor']:.2f}",
                f"{check['adp_c']:.2f}",
                f"{final['shr']:.4f}",
                f"{final['dew_margin_k']:+.2f}",
                f"{check['net_sensible_w']:.0f}",
            ]


def verify(text, study):
    content = " ".join(text.split())
    for line in rows(study):
        if TITLE not in content or content.count(" ".join(line)) != 1:
            raise ValueError("Cooling coil correction report " + line[0])
