"""Limited preconditioning after an observed subhourly coil overload.

The first simulation records the uncontrolled requests. Later simulations
can bypass some coil flow during unoccupied operation. Derive the new coil
state by dry-air mixing and carry it through the fan and zone actuators.
The occupied thermostat, fan volume, humidity target and equipment limits
are immutable. Occupied capacity violations continue to reject a trial.
"""

import math

POLICY = "unoccupied_coil_bypass"
RATINGS = {
    "Cooling": "cooling_kw",
    "Heating": "heat_kw",
    "Reheat": "resistance_reheat_kw",
}


def wet_sequence(rule):
    # At treated fraction f the residual trim per kg dry air is
    # Trim - (1-f) * [Cold - (Wmix-Ws)*(2501000+1860*Ts)].
    # Independently require Wmix - f*(Wmix-Ws) <= limit. Never lift
    # the original capacity limit or change the temperature request.
    return [
        "SET RequestedTs = Ts",
        f"IF (Hour == {rule['hour_end'] - 1}) && (Trim > 0) && (Wmix > (Ws + 0.00000001))",
        "SET MoistLoad = (Wmix - Ws) * (2501000 + (1860 * Ts))",
        "SET Sensible = Cold - MoistLoad",
        "SET DemandCap = 0",
        "IF Sensible > Trim",
        "SET DemandCap = Cold * (1 - (Trim / Sensible))",
        "ENDIF",
        f"SET Guard = @Max 0 (Wmix - {rule['limit_w']:.10f})",
        "SET FloorDuty = Cold * (Guard / (Wmix - Ws))",
        "SET DemandCap = @Max DemandCap FloorDuty",
        "IF (DemandCap < MaxCold) && (DemandCap < Cold)",
        "SET RevisedTrim = Trim - ((1 - (DemandCap / Cold)) * Sensible)",
        "IF RevisedTrim <= MaxTrim",
        "SET MaxCold = DemandCap",
        "SET PeakClip = 1",
        "ENDIF",
        "ENDIF",
        "ENDIF",
    ]


def verify_wet_step(rule):
    return [
        "IF PeakClip > 0",
        f"IF (Ws > {rule['limit_w'] + 1e-8:.10f}) || ((@Abs (Ts - RequestedTs)) > 0.001)",
        "SET PeakFault = 1",
        "ENDIF",
        "ENDIF",
    ]


def limit(unit, fan_w, *, prestart=None):
    cool, heat, trim = (unit[k] * 1000 for k in RATINGS.values())
    return [
        "SET Reduced = 0",
        *(["SET PeakClip = 0", "SET PeakFault = 0"] if prestart else []),
        "IF (PeopleOn == 0) && (RunSignal > 0)",
        f"SET MaxCold = {cool:.5f} / FlowTotal",
        f"SET MaxHot = {heat:.5f} / FlowTotal",
        f"SET MaxTrim = {trim:.5f} / FlowTotal",
        *(wet_sequence(prestart) if prestart else []),
        "IF (Cold > MaxCold) || (Hot > MaxHot) || (Trim > MaxTrim)",
        "SET Reduced = 1",
        "IF Cold > MaxCold",
        "SET SplitFraction = MaxCold / Cold",
        "SET Ws = Wmix + (SplitFraction * (Ws - Wmix))",
        "SET Cold = MaxCold",
        "ENDIF",
        "SET Hot = @Min Hot MaxHot",
        "SET Hcoil = Hmix + Hot - Cold",
        "SET CpSup = 1006 + (1860 * Ws)",
        "SET DewOut = @TdpFnWPb Ws WeatherP",
        "SET CoilTarget = (Hcoil - (2501000 * Ws)) / CpSup",
        f"SET FanRise = {fan_w:.6f} / FlowTotal",
        "SET NeedTrim = (CpSup * (Ts - CoilTarget)) - FanRise",
        "SET Trim = @Max 0 (@Min NeedTrim MaxTrim)",
        "SET Ts = CoilTarget + ((Trim + FanRise) / CpSup)",
        *(verify_wet_step(prestart) if prestart else []),
        "ENDIF",
        "ENDIF",
    ]


def trigger(b, result):
    air = b["shared_air"]
    if "heat_rejection" not in air or air.get("coil_bypass") is not True:
        return {}
    return {
        name: r["component_peaks"]
        for name, r in result["systems"].items()
        if "capacity" in r["issues"]
    }


def measure(con, key, unit, q, settings):
    peaks = {}
    for code, field in RATINGS.items():
        data = con.execute(
            """
            SELECT x.MaxValue, x.MaxMonth, x.MaxDay, x.MaxHour, x.MaxStartMinute, x.MaxMinute
            FROM ReportExtendedData x JOIN ReportData r USING(ReportDataIndex)
            JOIN ReportDataDictionary d USING(ReportDataDictionaryIndex)
            WHERE d.KeyValue='EMS' AND d.Name=? AND d.Units='W' AND d.ReportingFrequency='Run Period'
            """,
            (key + " " + code,),
        ).fetchall()
        if len(data) != 1:
            raise ValueError("Missing component peak " + key + " " + code)
        peak, *stamp = data[0]
        if not (math.isfinite(peak) and peak + 1e-5 >= q[code].max()):
            raise ValueError("Invalid component peak " + key + " " + code)
        peaks[code] = dict(kw=peak / 1000, limit_kw=unit[field], engine_timestamp=stamp)
    reduced = 0.0
    if "Limited" in q:
        trace = q["Limited"]
        if (
            min(trace) < 0
            or max(trace) > 1 + 1e-8
            or any(trace[h - 1 :: 24].max() > 0 for h in settings["awake_hours"])
        ):
            raise ValueError("Capacity intervention outside preconditioning " + key)
        reduced = float(trace.sum())
    return dict(component_peaks=peaks, limited_h=reduced)
