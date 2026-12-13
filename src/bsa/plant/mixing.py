"""Balanced outdoor air with explicitly permitted return and a common mixed-air fraction."""

import math

from bsa.field.physics import GetMoistAirEnthalpy, GetSatVapPres, GetHumRatioFromVapPres
from .wenta import number


def state(first, second, pressure):
    """Forward AdiabaticMixing from python-hvac. See mixing.json and mixing.LICENSE.

    Copyright (c) 2023 Tom Christiaens, MIT. Inlets are (kg dry air/s, C,
    kg water/kg dry air). Assumes negligible heat exchange and no condensation.
    """
    m_da_i1, t_ai1, w_ai1 = first
    m_da_i2, t_ai2, w_ai2 = second
    number(pressure, "barometric pressure", positive=True)
    for m, t, w in (first, second):
        number(m, "dry air mass")
        number(w, "humidity ratio")
        if (
            not math.isfinite(t)
            or w > GetHumRatioFromVapPres(GetSatVapPres(t), pressure) + 1e-8
        ):
            raise ValueError("Outside unsaturated air mixer range")
    m_da_o = number(m_da_i1 + m_da_i2, "mixed dry air mass", positive=True)
    h_ai1 = GetMoistAirEnthalpy(t_ai1, w_ai1)
    h_ai2 = GetMoistAirEnthalpy(t_ai2, w_ai2)
    x = m_da_i1 / m_da_o
    h_ao = x * h_ai1 + (1 - x) * h_ai2
    w_ao = x * w_ai1 + (1 - x) * w_ai2
    t_ao = (h_ao / 1000 - 2501 * w_ao) / (1.006 + 1.86 * w_ao)
    if w_ao > GetHumRatioFromVapPres(GetSatVapPres(t_ao), pressure) + 1e-8:
        raise ValueError("Condensation in mixing chamber requires review")
    dry = m_da_i1 + m_da_i2 - m_da_o
    vapour = m_da_i1 * w_ai1 + m_da_i2 * w_ai2 - m_da_o * w_ao
    energy = (
        m_da_i1 * h_ai1 + m_da_i2 * h_ai2 - m_da_o * GetMoistAirEnthalpy(t_ao, w_ao)
    )
    if abs(dry) > 1e-8 or abs(vapour) > 1e-8 or abs(energy) > 0.01:
        raise ValueError("Air mixing mass or energy balance")
    return dict(kg_s=m_da_o, dry_c=t_ao, humidity_ratio=w_ao, enthalpy_j_kg=h_ao)


def duty(rows, air, unit):
    cfg = air["return_air"]
    if (
        not isinstance(cfg, dict)
        or set(cfg) != {"source", "eligible_uses", "minimum_fraction", "basis"}
        or cfg["basis"] not in ("brief", "assumption")
        or not isinstance(cfg["source"], str)
        or not cfg["source"].strip()
        or not isinstance(cfg["eligible_uses"], list)
        or not cfg["eligible_uses"]
        or not all(isinstance(v, str) and v.strip() for v in cfg["eligible_uses"])
        or number(cfg["minimum_fraction"], "minimum outdoor share") > 1
    ):
        raise ValueError(
            "Specify source, permitted return uses and minimum outdoor fraction"
        )
    allowed = unit.get("mixing_box") is True and all(
        r["duty"]["program"]["use"] in cfg["eligible_uses"] for r in rows.values()
    )
    limits = {
        k: number(r["duty"]["program"]["outdoor_lps"], "outdoor flow")
        / number(r["flow_lps"], "supply flow", positive=True)
        for k, r in rows.items()
    }
    if not limits:
        raise ValueError("No rooms for air mixing")
    critical = max(limits, key=limits.get)
    fraction = max(limits[critical], cfg["minimum_fraction"] if allowed else 1.0)
    if fraction > 1 + 1e-9:
        raise ValueError("Insufficient outdoor air " + critical)
    q = math.fsum(v["flow_lps"] * 3.6 for v in rows.values())
    fresh = min(q, math.ceil(q * fraction - 1e-8))
    return dict(
        eligible=allowed,
        critical=critical,
        oa_fraction=fresh / q,
        outdoor_m3h=fresh,
        relief_m3h=fresh,
        recirculated_m3h=q - fresh,
        return_m3h=q,
        delivered_lps={k: r["flow_lps"] * fresh / q for k, r in rows.items()},
        source=cfg["source"],
        basis=cfg["basis"],
    )


def confirm(net, rows):
    target = net["air_balance"]
    q = {s: net["ducts"]["D" + s + net["tag"]]["q"] for s in ("OA", "EA")}
    if (
        any(abs(v - target["outdoor_m3h"]) > 0.05 for v in q.values())
        or abs(q["OA"] - q["EA"]) > 0.05
    ):
        raise ValueError("Intake and relief imbalance")
    total = sum(r["flow_lps"] * 3.6 for r in rows.values())
    for k, r in rows.items():
        observed = r["flow_lps"] * q["OA"] / total
        if (
            observed + 0.01 < r["duty"]["program"]["outdoor_lps"]
            or abs(observed - target["delivered_lps"][k]) > 0.01
        ):
            raise ValueError("Insufficient outdoor air " + k)
