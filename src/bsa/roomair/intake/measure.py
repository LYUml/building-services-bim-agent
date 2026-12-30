"""Reconcile actual fan work, mechanical delivery and separate outdoor infiltration."""

from math import fsum

import numpy as np

from . import background
from .objects import CRANKCASE, DEFROST, FLOW, INFILTRATION, POWER


def _check(values, target, context):
    if values.shape != (8760,) or not np.allclose(values, target, rtol=1e-8, atol=1e-10):
        raise ValueError("Outdoor-air hourly mismatch: " + context)


def _heating(zones, val):
    """The heating end-use meter includes defrost and crankcase electricity."""
    totals = {}
    measured = np.zeros(8760)
    for label, variable, component in (
        ("heating_coil", "Heating Coil Electricity Energy", "HEATING COIL"),
        ("supplemental", "Heating Coil Electricity Energy", "SUPP HEATING COIL"),
        ("defrost", DEFROST, "HEATING COIL"),
        ("crankcase", CRANKCASE, "HEATING COIL"),
    ):
        group = sum(val(k + " PTHP " + component, variable) for k in zones)
        if (group < 0).any():
            raise ValueError("Negative heat pump electrical work")
        measured += group
        totals[label + "_kwh"] = float(group.sum() / 3600000)
    _check(measured, val(None, "Heating:Electricity"), "heating end uses")
    return totals


def review(con, brief, zones, val):
    from .audit import nominal

    nominal(con, brief, zones)
    spec = brief["_intake"]
    feeds = spec["zones"]
    for name, expected in ((FLOW, feeds), (POWER, feeds), (INFILTRATION, zones)):
        rows = con.execute(
            "SELECT KeyValue FROM ReportDataDictionary WHERE Name=? AND ReportingFrequency='Hourly'", (name,)
        )
        if sorted(row[0] for row in rows) != sorted(expected):
            raise ValueError("Wrong ventilation zones in " + name)
    metered = np.zeros(8760)
    for key, zone in zones.items():
        ach = background(brief, key)
        _check(val(key, INFILTRATION, "ach"), ach, key + " background infiltration")
        row = feeds.get(key)
        if row:
            q = val(key, FLOW, "m3/s")
            joules = val(key, POWER)
            _check(q, row["flow_l_s"] / 1000, key + " standard volume flow")
            _check(joules, q * row["pressure_pa"] * 3600 / row["total_efficiency"], key + " fan electricity")
            work = joules / 3600000
            metered += work
            incoming = dict(**row, volume_m3=float(q.sum() * 3600), ventilation_fan_kwh=float(work.sum()))
        else:
            incoming = dict(
                flow_l_s=0.0, pressure_pa=None, total_efficiency=None, volume_m3=0.0, ventilation_fan_kwh=0.0
            )
        zone["outdoor_air"] = dict(background_ach=ach, **incoming)
    totals = dict(
        source=spec["source"],
        all_zone_heating_electricity=_heating(zones, val),
        zones=sorted(feeds),
        hours=8760,
        flow_l_s=fsum(row["flow_l_s"] for row in feeds.values()),
        volume_m3=fsum(zone["outdoor_air"]["volume_m3"] for zone in zones.values()),
        ventilation_fan_kwh=float(metered.sum()),
        background_ach=spec["background_ach"],
        other_zones_background_ach=brief["loads"]["ach"],
        basis="Constant standard-density intake. Background infiltration is additional. Fan electricity is included in HVAC and facility meters.",
    )
    return totals, metered


def records_with_intake(records, design, case):
    from math import isclose

    totals = case["outdoor_air"]
    supplied = []
    for rec, row in zip(records, design, strict=True):
        key = rec["zone"]
        obs = case["zones"][key]["outdoor_air"]
        feed = row.get("outdoor_air")
        if feed:
            supplied.append(key)
            if any(
                feed[k] != obs[k] for k in ("flow_l_s", "pressure_pa", "total_efficiency", "background_ach")
            ) or not isclose(
                feed["design_fan_w"] * case["hours"] / 1000, obs["ventilation_fan_kwh"], abs_tol=1e-8
            ):
                raise ValueError("Mechanical design and annual simulation disagree: " + key)
        elif obs["flow_l_s"] != 0 or obs["ventilation_fan_kwh"] != 0:
            raise ValueError("Mechanical intake in unserved room " + key)
        rec.update(
            background_ach=obs["background_ach"],
            intake_l_s=obs["flow_l_s"],
            intake_pressure_pa=obs["pressure_pa"],
            intake_total_efficiency=obs["total_efficiency"],
            intake_volume_m3=obs["volume_m3"],
            ventilation_fan_kwh=obs["ventilation_fan_kwh"],
        )
    if sorted(supplied) != totals["zones"] or not isclose(
        fsum(r["ventilation_fan_kwh"] for r in records), totals["ventilation_fan_kwh"], abs_tol=1e-8
    ):
        raise ValueError("Mechanical intake scope or fan total differs")
